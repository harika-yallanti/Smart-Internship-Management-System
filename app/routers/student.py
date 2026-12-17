from datetime import date, time, datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from app.services.time_service import get_utc_now, format_india_time
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from sqlalchemy import String, cast, or_

import fitz
from docx import Document

from fastapi import UploadFile, File
from fastapi.responses import FileResponse

from app.config import settings
import zipfile

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from app.services.template_service import templates
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.models import (
    User,
    StudentProfile,
    CompanyProfile,
    Internship,
    InternshipApplication,
    Resume,
    Task,
    Attendance,
    DailyWorkReport,
    WeeklyWorkReport,
    LeaveRequest,
    InternshipMilestone,
    PerformanceEvaluation
)
from app.services.ai_resume_service import analyze_resume
from app.services.skill_match_service import analyze_resume_skill_match
from app.services.notification_service import create_notification

router = APIRouter(prefix="/student", tags=["Student"])




def get_student_access(request: Request, db: Session):
    user_id = request.session.get("user_id")

    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    user = db.query(User).filter(
        User.id == user_id,
        User.is_active == True
    ).first()

    if not user:
        request.session.clear()
        return RedirectResponse(url="/login", status_code=303)

    if user.role != "student":
        return RedirectResponse(url="/dashboard", status_code=303)

    student = db.query(StudentProfile).filter(
        StudentProfile.user_id == user.id
    ).first()

    if not student:
        return RedirectResponse(url="/dashboard", status_code=303)

    return user, student


def normalize_skills(value):
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, list):
        items = value
    else:
        items = []

    return {
        str(item).strip().casefold()
        for item in items
        if item and str(item).strip()
    }

INDIA_TIMEZONE = ZoneInfo("Asia/Kolkata")


def get_india_now():
    return datetime.now(timezone.utc).astimezone(INDIA_TIMEZONE)




@router.get("/internships")
def student_internships(
    request: Request,
    keyword: str = "",
    skills: str = "",
    location: str = "",
    company: str = "",
    duration: str = "",
    min_stipend: str = "",
    max_stipend: str = "",
    internship_type: str = "",
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    query = (
        db.query(Internship)
        .join(CompanyProfile)
        .filter(
            Internship.status == "open",
            CompanyProfile.is_approved == True
        )
        .filter(
            (Internship.application_deadline == None)
            | (Internship.application_deadline >= date.today())
        )
    )

    keyword = keyword.strip()
    skills = skills.strip()
    location = location.strip()
    company = company.strip()
    internship_type = internship_type.strip()

    if keyword:
        search_term = f"%{keyword}%"
        query = query.filter(
            or_(
                Internship.title.ilike(search_term),
                Internship.description.ilike(search_term),
                CompanyProfile.company_name.ilike(search_term)
            )
        )

    if skills:
        query = query.filter(
            cast(Internship.required_skills, String).ilike(
                f"%{skills}%"
            )
        )

    if location:
        query = query.filter(
            Internship.location.ilike(f"%{location}%")
        )

    if company:
        query = query.filter(
            CompanyProfile.company_name.ilike(f"%{company}%")
        )

    if internship_type:
        query = query.filter(
            Internship.internship_type.ilike(internship_type)
        )

    if duration:
        try:
            duration_value = int(duration)
            if duration_value > 0:
                query = query.filter(
                    Internship.duration_months == duration_value
                )
        except ValueError:
            duration = ""

    if min_stipend:
        try:
            min_value = Decimal(min_stipend)
            if min_value >= 0:
                query = query.filter(
                    Internship.stipend >= min_value
                )
        except (ValueError, ArithmeticError):
            min_stipend = ""

    if max_stipend:
        try:
            max_value = Decimal(max_stipend)
            if max_value >= 0:
                query = query.filter(
                    Internship.stipend <= max_value
                )
        except (ValueError, ArithmeticError):
            max_stipend = ""

    internships = (
        query
        .order_by(Internship.created_at.desc())
        .all()
    )

    applied_ids = {
        application.internship_id
        for application in db.query(InternshipApplication).filter(
            InternshipApplication.student_id == student.id
        ).all()
    }

    return templates.TemplateResponse(
        request=request,
        name="student_internships.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "internships": internships,
            "applied_ids": applied_ids,
            "filters": {
                "keyword": keyword,
                "skills": skills,
                "location": location,
                "company": company,
                "duration": duration,
                "min_stipend": min_stipend,
                "max_stipend": max_stipend,
                "internship_type": internship_type
            }
        }
    )

@router.get("/internships/{internship_id}")
def internship_details(
    internship_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    internship = (
        db.query(Internship)
        .join(CompanyProfile)
        .filter(
            Internship.id == internship_id,
            Internship.status == "open",
            CompanyProfile.is_approved == True
        )
        .first()
    )

    if not internship:
        return RedirectResponse(
            url="/student/internships?not_found=1",
            status_code=303
        )

    existing_application = db.query(
        InternshipApplication
    ).filter(
        InternshipApplication.student_id == student.id,
        InternshipApplication.internship_id == internship.id
    ).first()

    resumes = db.query(Resume).filter(
        Resume.student_id == student.id
    ).order_by(
        Resume.is_primary.desc(),
        Resume.uploaded_at.desc()
    ).all()

    primary_resume = next(
        (resume for resume in resumes if resume.is_primary),
        resumes[0] if resumes else None
    )

    resume_match = None

    if primary_resume:
        resume_match = analyze_resume_skill_match(
            primary_resume.extracted_text or "",
            internship.required_skills
        )

    return templates.TemplateResponse(
        request=request,
        name="student_internship_details.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "internship": internship,
            "resumes": resumes,
            "primary_resume": primary_resume,
            "resume_match": resume_match,
            "existing_application": existing_application
        }
    )

@router.post("/internships/{internship_id}/apply")
def apply_for_internship(
    internship_id: int,
    request: Request,
    resume_id: int | None = Form(default=None),
    cover_letter: str = Form(default=""),
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    internship = (
        db.query(Internship)
        .join(CompanyProfile)
        .filter(
            Internship.id == internship_id,
            Internship.status == "open",
            CompanyProfile.is_approved == True
        )
        .first()
    )

    if not internship:
        return RedirectResponse(
            url="/student/internships?not_found=1",
            status_code=303
        )

    if (
        internship.application_deadline
        and internship.application_deadline < date.today()
    ):
        return RedirectResponse(
            url=f"/student/internships/{internship_id}?expired=1",
            status_code=303
        )

    existing_application = db.query(
        InternshipApplication
    ).filter(
        InternshipApplication.student_id == student.id,
        InternshipApplication.internship_id == internship.id
    ).first()

    if existing_application:
        return RedirectResponse(
            url=f"/student/internships/{internship_id}?already_applied=1",
            status_code=303
        )

    selected_resume = None

    if resume_id is not None:
        selected_resume = db.query(Resume).filter(
            Resume.id == resume_id,
            Resume.student_id == student.id
        ).first()

        if not selected_resume:
            return RedirectResponse(
                url=f"/student/internships/{internship_id}?invalid_resume=1",
                status_code=303
            )

        skill_match = None

    if selected_resume:
        resume_match = analyze_resume_skill_match(
            selected_resume.extracted_text or "",
            internship.required_skills
        )

        skill_match = resume_match["score"]

    application = InternshipApplication(
        student_id=student.id,
        internship_id=internship.id,
        resume_id=selected_resume.id if selected_resume else None,
        cover_letter=cover_letter.strip() or None,
        skill_match_score=skill_match,
        status="applied"
    )

    db.add(application)
    db.commit()

    return RedirectResponse(
        url="/student/applications?applied=1",
        status_code=303
    )


@router.get("/applications")
def student_applications(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    applications = (
        db.query(InternshipApplication)
        .filter(
            InternshipApplication.student_id == student.id
        )
        .order_by(
            InternshipApplication.applied_at.desc()
        )
        .all()
    )

    return templates.TemplateResponse(
    request=request,
    name="student_applications.html",
    context={
        "request": request,
        "user": user,
        "student": student,
        "applications": applications
    }
)


@router.get("/resumes")
def student_resumes(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    resumes = db.query(Resume).filter(
        Resume.student_id == student.id
    ).order_by(
        Resume.is_primary.desc(),
        Resume.uploaded_at.desc()
    ).all()

    return templates.TemplateResponse(
        request=request,
        name="student_resumes.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "resumes": resumes
        }
    )


@router.post("/resumes/upload")
def upload_student_resume(
    request: Request,
    resume_file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    original_name = Path(
        (resume_file.filename or "").replace("\\", "/")
    ).name

    extension = Path(original_name).suffix.lower()

    if extension not in [".pdf", ".docx"]:
        return RedirectResponse(
            url="/student/resumes?error=invalid_type",
            status_code=303
        )

    content = resume_file.file.read(
        settings.MAX_UPLOAD_SIZE + 1
    )

    if not content:
        return RedirectResponse(
            url="/student/resumes?error=empty",
            status_code=303
        )

    if len(content) > settings.MAX_UPLOAD_SIZE:
        return RedirectResponse(
            url="/student/resumes?error=too_large",
            status_code=303
        )

    extracted_text = ""

    try:
        if extension == ".pdf":
            if not content.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF")

            pdf = fitz.open(
                stream=content,
                filetype="pdf"
            )

            extracted_text = "\n".join(
                page.get_text()
                for page in pdf
            )

            pdf.close()

        else:
            if not content.startswith(b"PK"):
                raise ValueError("Invalid DOCX")

            document = Document(BytesIO(content))

            extracted_text = "\n".join(
                paragraph.text
                for paragraph in document.paragraphs
            )

    except Exception:
        return RedirectResponse(
            url="/student/resumes?error=invalid_file",
            status_code=303
        )

    resume_directory = (
        settings.UPLOAD_DIR
        / "resumes"
        / str(student.id)
    )

    resume_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    stored_name = f"{uuid4().hex}{extension}"
    destination = resume_directory / stored_name

    destination.write_bytes(content)

    existing_resume = db.query(Resume).filter(
        Resume.student_id == student.id
    ).first()

    resume = Resume(
        student_id=student.id,
        file_name=original_name,
        file_path=str(destination.resolve()),
        file_type=extension.lstrip("."),
        file_size=len(content),
        extracted_text=extracted_text,
        is_primary=existing_resume is None
    )

    try:
        db.add(resume)
        db.commit()
    except Exception:
        db.rollback()
        destination.unlink(missing_ok=True)
        raise

    return RedirectResponse(
        url="/student/resumes?uploaded=1",
        status_code=303
    )


@router.get("/resumes/{resume_id}/download")
def download_student_resume(
    resume_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    resume = db.query(Resume).filter(
        Resume.id == resume_id,
        Resume.student_id == student.id
    ).first()

    if not resume:
        return RedirectResponse(
            url="/student/resumes?error=not_found",
            status_code=303
        )

    upload_root = settings.UPLOAD_DIR.resolve()
    file_path = Path(resume.file_path).resolve()

    if not file_path.is_relative_to(upload_root):
        return RedirectResponse(
            url="/student/resumes?error=invalid_path",
            status_code=303
        )

    if not file_path.is_file():
        return RedirectResponse(
            url="/student/resumes?error=file_missing",
            status_code=303
        )

    return FileResponse(
        path=file_path,
        filename=resume.file_name
    )

@router.post("/resumes/{resume_id}/primary")
def set_primary_resume(
    resume_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    resume = db.query(Resume).filter(
        Resume.id == resume_id,
        Resume.student_id == student.id
    ).first()

    if not resume:
        return RedirectResponse(
            url="/student/resumes?error=not_found",
            status_code=303
        )

    try:
        db.query(Resume).filter(
            Resume.student_id == student.id
        ).update(
            {Resume.is_primary: False},
            synchronize_session=False
        )

        resume.is_primary = True
        db.commit()

    except Exception:
        db.rollback()
        raise

    return RedirectResponse(
        url="/student/resumes?primary_updated=1",
        status_code=303
    )


@router.post("/resumes/{resume_id}/delete")
def delete_student_resume(
    resume_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    resume = db.query(Resume).filter(
        Resume.id == resume_id,
        Resume.student_id == student.id
    ).first()

    if not resume:
        return RedirectResponse(
            url="/student/resumes?error=not_found",
            status_code=303
        )

    linked_application = db.query(
        InternshipApplication
    ).filter(
        InternshipApplication.resume_id == resume.id
    ).first()

    if linked_application:
        return RedirectResponse(
            url="/student/resumes?error=resume_in_use",
            status_code=303
        )

    student_resume_directory = (
        settings.UPLOAD_DIR / "resumes" / str(student.id)
    ).resolve()

    file_path = Path(resume.file_path).resolve()

    if not file_path.is_relative_to(student_resume_directory):
        return RedirectResponse(
            url="/student/resumes?error=invalid_path",
            status_code=303
        )

    was_primary = resume.is_primary

    try:
        db.delete(resume)
        db.flush()

        if was_primary:
            next_resume = db.query(Resume).filter(
                Resume.student_id == student.id
            ).order_by(
                Resume.uploaded_at.desc(),
                Resume.id.desc()
            ).first()

            if next_resume:
                next_resume.is_primary = True

        db.commit()

    except Exception:
        db.rollback()
        raise

    if file_path.is_file():
        file_path.unlink()

    return RedirectResponse(
        url="/student/resumes?deleted=1",
        status_code=303
    )

@router.post("/resumes/{resume_id}/analyze")
def analyze_student_resume(
    resume_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    resume = db.query(Resume).filter(
        Resume.id == resume_id,
        Resume.student_id == student.id
    ).first()

    if not resume:
        return RedirectResponse(
            url="/student/resumes?error=not_found",
            status_code=303
        )

    if not resume.extracted_text or not resume.extracted_text.strip():
        return RedirectResponse(
            url="/student/resumes?error=no_text",
            status_code=303
        )

    try:
        analysis = analyze_resume(resume.extracted_text)

        resume.ats_score = analysis["ats_score"]
        resume.analysis_result = analysis

        db.commit()

    except ValueError:
        db.rollback()

        return RedirectResponse(
            url=f"/student/resumes?error=analysis_failed",
            status_code=303
        )

    except Exception:
        db.rollback()

        return RedirectResponse(
            url="/student/resumes?error=ai_unavailable",
            status_code=303
        )

    return RedirectResponse(
        url=f"/student/resumes/{resume.id}/analysis",
        status_code=303
    )


@router.get("/resumes/{resume_id}/analysis")
def student_resume_analysis(
    resume_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    resume = db.query(Resume).filter(
        Resume.id == resume_id,
        Resume.student_id == student.id
    ).first()

    if not resume:
        return RedirectResponse(
            url="/student/resumes?error=not_found",
            status_code=303
        )

    if not resume.analysis_result:
        return RedirectResponse(
            url="/student/resumes?error=not_analyzed",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="student_resume_analysis.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "resume": resume,
            "analysis": resume.analysis_result
        }
    )


def get_student_task(task_id: int, student_id: int, db: Session):
    return (
        db.query(Task)
        .join(InternshipApplication, Task.application_id == InternshipApplication.id)
        .filter(
            Task.id == task_id,
            InternshipApplication.student_id == student_id
        )
        .first()
    )


@router.get("/tasks")
def student_tasks(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    tasks = (
        db.query(Task)
        .join(InternshipApplication, Task.application_id == InternshipApplication.id)
        .filter(InternshipApplication.student_id == student.id)
        .order_by(Task.due_date.asc(), Task.created_at.desc())
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="student_tasks.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "tasks": tasks
        }
    )


@router.get("/tasks/{task_id}")
def student_task_details(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    task = get_student_task(task_id, student.id, db)

    if not task:
        return RedirectResponse(
            url="/student/tasks?error=not_found",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="student_task_details.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "task": task,
            "today": date.today()
        }
    )


@router.post("/tasks/{task_id}/submit")
def submit_student_task(
    task_id: int,
    request: Request,
    submission_text: str = Form(""),
    submission_file: UploadFile = File(None),
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    task = get_student_task(task_id, student.id, db)

    if not task:
        return RedirectResponse(
            url="/student/tasks?error=not_found",
            status_code=303
        )

    if task.status == "completed":
        return RedirectResponse(
            url=f"/student/tasks/{task.id}?error=locked",
            status_code=303
        )

    submission_text = submission_text.strip()

    new_file_path = None
    old_file_path = None
    original_file_name = None
    file_size = None

    if submission_file and submission_file.filename:
        original_file_name = (
            submission_file.filename.replace("\\", "/").split("/")[-1]
        )

        extension = Path(original_file_name).suffix.lower()

        if extension not in {".pdf", ".docx", ".zip", ".txt"}:
            return RedirectResponse(
                url=f"/student/tasks/{task.id}?error=invalid_file",
                status_code=303
            )

        file_data = submission_file.file.read(
            settings.MAX_UPLOAD_SIZE + 1
        )

        if not file_data:
            return RedirectResponse(
                url=f"/student/tasks/{task.id}?error=empty_file",
                status_code=303
            )

        if len(file_data) > settings.MAX_UPLOAD_SIZE:
            return RedirectResponse(
                url=f"/student/tasks/{task.id}?error=file_too_large",
                status_code=303
            )

        valid_file = False

        if extension == ".pdf":
            valid_file = file_data.startswith(b"%PDF-")

        elif extension == ".txt":
            try:
                file_data.decode("utf-8")
                valid_file = True
            except UnicodeDecodeError:
                valid_file = False

        elif extension == ".zip":
            valid_file = zipfile.is_zipfile(BytesIO(file_data))

        elif extension == ".docx":
            if zipfile.is_zipfile(BytesIO(file_data)):
                with zipfile.ZipFile(BytesIO(file_data)) as archive:
                    names = archive.namelist()
                    valid_file = (
                        "[Content_Types].xml" in names
                        and "word/document.xml" in names
                    )

        if not valid_file:
            return RedirectResponse(
                url=f"/student/tasks/{task.id}?error=invalid_file",
                status_code=303
            )

        upload_directory = (
            settings.UPLOAD_DIR / "task_submissions" / str(student.id)
        )
        upload_directory.mkdir(parents=True, exist_ok=True)

        stored_name = f"{uuid4().hex}{extension}"
        new_file_path = upload_directory / stored_name

        new_file_path.write_bytes(file_data)
        file_size = len(file_data)

    existing_file = bool(task.submission_file_path)

    if not submission_text and not new_file_path and not existing_file:
        return RedirectResponse(
            url=f"/student/tasks/{task.id}?error=empty_submission",
            status_code=303
        )

    if new_file_path and task.submission_file_path:
        old_file_path = Path(task.submission_file_path)

    try:
        if submission_text:
            task.submission_text = submission_text

        if new_file_path:
            task.submission_file_name = original_file_name
            task.submission_file_path = str(new_file_path.resolve())
            task.submission_file_size = file_size

        task.status = "submitted"
        task.submitted_at = get_utc_now()

        create_notification(
            db=db,
            user_id=task.mentor.user.id,
            title="Task Submitted",
            message=f"A student submitted the task: {task.title}.",
            notification_type="task",
            action_url=f"/mentor/tasks/{task.id}"
        )

        db.commit()

    except Exception:
        db.rollback()

        if new_file_path and new_file_path.is_file():
            new_file_path.unlink()

        raise

    if old_file_path and old_file_path.is_file():
        old_file_path.unlink()

    return RedirectResponse(
        url=f"/student/tasks/{task.id}?submitted=1",
        status_code=303
    )


@router.get("/tasks/{task_id}/download")
def download_student_task_submission(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    task = get_student_task(task_id, student.id, db)

    if not task or not task.submission_file_path:
        return RedirectResponse(
            url=f"/student/tasks/{task_id}?error=file_not_found",
            status_code=303
        )

    student_directory = (
        settings.UPLOAD_DIR / "task_submissions" / str(student.id)
    ).resolve()

    file_path = Path(task.submission_file_path).resolve()

    if not file_path.is_relative_to(student_directory) or not file_path.is_file():
        return RedirectResponse(
            url=f"/student/tasks/{task_id}?error=invalid_path",
            status_code=303
        )

    return FileResponse(
        path=file_path,
        filename=task.submission_file_name
    )


@router.get("/reports")
def student_daily_reports(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    reports = (
        db.query(DailyWorkReport)
        .join(
            InternshipApplication,
            DailyWorkReport.application_id == InternshipApplication.id
        )
        .filter(InternshipApplication.student_id == student.id)
        .order_by(
            DailyWorkReport.report_date.desc(),
            DailyWorkReport.submitted_at.desc()
        )
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="student_daily_reports.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "reports": reports
        }
    )


@router.get("/reports/new")
def new_student_daily_report(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    applications = (
        db.query(InternshipApplication)
        .filter(
            InternshipApplication.student_id == student.id,
            InternshipApplication.status == "selected"
        )
        .order_by(InternshipApplication.applied_at.desc())
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="student_daily_report_form.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "applications": applications,
            "report": None,
            "today": get_india_now().date().isoformat(),
            "error": request.query_params.get("error")
        }
    )


@router.post("/reports/new")
def create_student_daily_report(
    request: Request,
    application_id: int = Form(...),
    report_date: date = Form(...),
    work_summary: str = Form(...),
    tasks_completed: str = Form(...),
    challenges: str = Form(""),
    next_day_plan: str = Form(""),
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    application = db.query(InternshipApplication).filter(
        InternshipApplication.id == application_id,
        InternshipApplication.student_id == student.id,
        InternshipApplication.status == "selected"
    ).first()

    if not application:
        return RedirectResponse(
            "/student/reports/new?error=invalid_application",
            status_code=303
        )

    if report_date > get_india_now().date():
        return RedirectResponse(
            "/student/reports/new?error=future_date",
            status_code=303
        )

    work_summary = work_summary.strip()
    tasks_completed = tasks_completed.strip()
    challenges = challenges.strip()
    next_day_plan = next_day_plan.strip()

    if not work_summary or not tasks_completed:
        return RedirectResponse(
            "/student/reports/new?error=required_fields",
            status_code=303
        )

    existing_report = db.query(DailyWorkReport).filter(
        DailyWorkReport.application_id == application_id,
        DailyWorkReport.report_date == report_date
    ).first()

    if existing_report:
        return RedirectResponse(
            "/student/reports/new?error=duplicate",
            status_code=303
        )

    report = DailyWorkReport(
        application_id=application_id,
        report_date=report_date,
        work_summary=work_summary,
        tasks_completed=tasks_completed,
        challenges=challenges or None,
        next_day_plan=next_day_plan or None,
        status="submitted"
    )

    try:
        db.add(report)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return RedirectResponse(
        "/student/reports?success=submitted",
        status_code=303
    )


@router.get("/reports/{report_id}/edit")
def edit_student_daily_report(
    report_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    report = (
        db.query(DailyWorkReport)
        .join(
            InternshipApplication,
            DailyWorkReport.application_id == InternshipApplication.id
        )
        .filter(
            DailyWorkReport.id == report_id,
            InternshipApplication.student_id == student.id
        )
        .first()
    )

    if not report:
        return RedirectResponse(
            "/student/reports?error=not_found",
            status_code=303
        )

    if report.status != "needs_revision":
        return RedirectResponse(
            "/student/reports?error=not_editable",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="student_daily_report_form.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "applications": [],
            "report": report,
            "today": get_india_now().date().isoformat(),
            "error": request.query_params.get("error")
        }
    )


@router.post("/reports/{report_id}/edit")
def update_student_daily_report(
    report_id: int,
    request: Request,
    work_summary: str = Form(...),
    tasks_completed: str = Form(...),
    challenges: str = Form(""),
    next_day_plan: str = Form(""),
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    report = (
        db.query(DailyWorkReport)
        .join(
            InternshipApplication,
            DailyWorkReport.application_id == InternshipApplication.id
        )
        .filter(
            DailyWorkReport.id == report_id,
            InternshipApplication.student_id == student.id
        )
        .first()
    )

    if not report:
        return RedirectResponse(
            "/student/reports?error=not_found",
            status_code=303
        )

    if report.status != "needs_revision":
        return RedirectResponse(
            "/student/reports?error=not_editable",
            status_code=303
        )

    work_summary = work_summary.strip()
    tasks_completed = tasks_completed.strip()

    if not work_summary or not tasks_completed:
        return RedirectResponse(
            f"/student/reports/{report.id}/edit?error=required_fields",
            status_code=303
        )

    report.work_summary = work_summary
    report.tasks_completed = tasks_completed
    report.challenges = challenges.strip() or None
    report.next_day_plan = next_day_plan.strip() or None
    report.status = "submitted"
    report.mentor_feedback = None
    report.reviewed_at = None
    report.submitted_at = get_utc_now()

    db.commit()

    return RedirectResponse(
        "/student/reports?success=resubmitted",
        status_code=303
    )


@router.get("/weekly-reports")
def student_weekly_reports(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    reports = (
        db.query(WeeklyWorkReport)
        .join(
            InternshipApplication,
            WeeklyWorkReport.application_id == InternshipApplication.id
        )
        .filter(InternshipApplication.student_id == student.id)
        .order_by(
            WeeklyWorkReport.week_start_date.desc(),
            WeeklyWorkReport.submitted_at.desc()
        )
        .all()
    )

    return templates.TemplateResponse(
        request,
        "student_weekly_reports.html",
        {
            "request": request,
            "user": user,
            "student": student,
            "reports": reports
        }
    )


@router.get("/weekly-reports/new")
def new_student_weekly_report(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    applications = (
        db.query(InternshipApplication)
        .filter(
            InternshipApplication.student_id == student.id,
            InternshipApplication.status == "selected"
        )
        .all()
    )

    today = get_india_now().date()

    return templates.TemplateResponse(
        request,
        "student_weekly_report_form.html",
        {
            "request": request,
            "user": user,
            "student": student,
            "applications": applications,
            "report": None,
            "today": today.isoformat(),
            "error": request.query_params.get("error")
        }
    )


@router.post("/weekly-reports/new")
def create_student_weekly_report(
    request: Request,
    application_id: int = Form(...),
    week_date: date = Form(...),
    work_summary: str = Form(...),
    achievements: str = Form(...),
    challenges: str = Form(""),
    next_week_plan: str = Form(""),
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    application = (
        db.query(InternshipApplication)
        .filter(
            InternshipApplication.id == application_id,
            InternshipApplication.student_id == student.id,
            InternshipApplication.status == "selected"
        )
        .first()
    )

    if not application:
        return RedirectResponse(
            "/student/weekly-reports/new?error=invalid_application",
            status_code=303
        )

    today = get_india_now().date()

    if week_date > today:
        return RedirectResponse(
            "/student/weekly-reports/new?error=future_date",
            status_code=303
        )

    week_start_date = week_date - timedelta(days=week_date.weekday())
    week_end_date = week_start_date + timedelta(days=6)

    work_summary = work_summary.strip()
    achievements = achievements.strip()

    if not work_summary or not achievements:
        return RedirectResponse(
            "/student/weekly-reports/new?error=required_fields",
            status_code=303
        )

    existing_report = (
        db.query(WeeklyWorkReport)
        .filter(
            WeeklyWorkReport.application_id == application.id,
            WeeklyWorkReport.week_start_date == week_start_date
        )
        .first()
    )

    if existing_report:
        return RedirectResponse(
            "/student/weekly-reports/new?error=duplicate",
            status_code=303
        )

    report = WeeklyWorkReport(
        application_id=application.id,
        week_start_date=week_start_date,
        week_end_date=week_end_date,
        work_summary=work_summary,
        achievements=achievements,
        challenges=challenges.strip() or None,
        next_week_plan=next_week_plan.strip() or None,
        status="submitted"
    )

    try:
        db.add(report)
        db.commit()
    except IntegrityError:
        db.rollback()
        return RedirectResponse(
            "/student/weekly-reports/new?error=duplicate",
            status_code=303
        )

    return RedirectResponse(
        "/student/weekly-reports?success=submitted",
        status_code=303
    )


@router.get("/weekly-reports/{report_id}/edit")
def edit_student_weekly_report(
    report_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    report = (
        db.query(WeeklyWorkReport)
        .join(
            InternshipApplication,
            WeeklyWorkReport.application_id == InternshipApplication.id
        )
        .filter(
            WeeklyWorkReport.id == report_id,
            InternshipApplication.student_id == student.id
        )
        .first()
    )

    if not report:
        return RedirectResponse(
            "/student/weekly-reports?error=not_found",
            status_code=303
        )

    if report.status != "needs_revision":
        return RedirectResponse(
            "/student/weekly-reports?error=not_editable",
            status_code=303
        )

    return templates.TemplateResponse(
        request,
        "student_weekly_report_form.html",
        {
            "request": request,
            "user": user,
            "student": student,
            "applications": [],
            "report": report,
            "today": get_india_now().date().isoformat(),
            "error": request.query_params.get("error")
        }
    )


@router.post("/weekly-reports/{report_id}/edit")
def update_student_weekly_report(
    report_id: int,
    request: Request,
    work_summary: str = Form(...),
    achievements: str = Form(...),
    challenges: str = Form(""),
    next_week_plan: str = Form(""),
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    report = (
        db.query(WeeklyWorkReport)
        .join(
            InternshipApplication,
            WeeklyWorkReport.application_id == InternshipApplication.id
        )
        .filter(
            WeeklyWorkReport.id == report_id,
            InternshipApplication.student_id == student.id
        )
        .first()
    )

    if not report:
        return RedirectResponse(
            "/student/weekly-reports?error=not_found",
            status_code=303
        )

    if report.status != "needs_revision":
        return RedirectResponse(
            "/student/weekly-reports?error=not_editable",
            status_code=303
        )

    work_summary = work_summary.strip()
    achievements = achievements.strip()

    if not work_summary or not achievements:
        return RedirectResponse(
            f"/student/weekly-reports/{report.id}/edit?error=required_fields",
            status_code=303
        )

    report.work_summary = work_summary
    report.achievements = achievements
    report.challenges = challenges.strip() or None
    report.next_week_plan = next_week_plan.strip() or None
    report.status = "submitted"
    report.mentor_feedback = None
    report.reviewed_at = None
    report.submitted_at = get_utc_now()

    db.commit()

    return RedirectResponse(
        "/student/weekly-reports?success=resubmitted",
        status_code=303
    )


@router.get("/attendance")
def student_attendance(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access
    today = get_india_now().date()

    applications = (
        db.query(InternshipApplication)
        .filter(
            InternshipApplication.student_id == student.id,
            InternshipApplication.status == "selected"
        )
        .all()
    )

    application_ids = [application.id for application in applications]

    attendance_records = []
    approved_leaves = []

    if application_ids:
        attendance_records = (
            db.query(Attendance)
            .filter(Attendance.application_id.in_(application_ids))
            .order_by(
                Attendance.attendance_date.desc(),
                Attendance.created_at.desc()
            )
            .all()
        )

        approved_leaves = db.query(LeaveRequest).filter(
            LeaveRequest.application_id.in_(application_ids),
            LeaveRequest.leave_date == today,
            LeaveRequest.status == "approved"
        ).all()

    attendance_by_application = {}

    for record in attendance_records:
        attendance_by_application.setdefault(
            record.application_id, []
        ).append(record)

    today_records = {
        record.application_id: record
        for record in attendance_records
        if record.attendance_date == today
    }

    today_leaves = {
        leave.application_id: leave
        for leave in approved_leaves
    }

    return templates.TemplateResponse(
        request=request,
        name="student_attendance.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "applications": applications,
            "attendance_records": attendance_records,
            "attendance_by_application": attendance_by_application,
            "today_records": today_records,
            "today_leaves": today_leaves,
            "today": today
        }
    )


@router.post("/attendance/{application_id}/check-in")
def student_attendance_check_in(
    application_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    application = db.query(InternshipApplication).filter(
        InternshipApplication.id == application_id,
        InternshipApplication.student_id == student.id,
        InternshipApplication.status == "selected"
    ).with_for_update().first()

    if not application:
        return RedirectResponse(
            url="/student/attendance?error=not_eligible",
            status_code=303
        )

    now = get_india_now()
    today = now.date()

    approved_leave = db.query(LeaveRequest).filter(
        LeaveRequest.application_id == application.id,
        LeaveRequest.leave_date == today,
        LeaveRequest.status == "approved"
    ).first()

    if approved_leave and approved_leave.duration == "full_day":
        db.rollback()
        return RedirectResponse(
            url="/student/attendance?error=approved_full_day_leave",
            status_code=303
        )

    existing = db.query(Attendance).filter(
        Attendance.application_id == application.id,
        Attendance.attendance_date == today
    ).first()

    if existing:
        db.rollback()
        return RedirectResponse(
            url="/student/attendance?error=already_checked_in",
            status_code=303
        )

    expected_check_in = datetime.combine(
        today,
        time(10, 0)
    ).replace(tzinfo=INDIA_TIMEZONE)

    if approved_leave and approved_leave.duration == "first_half":
        expected_check_in = datetime.combine(
            today,
            time(14, 30)
        ).replace(tzinfo=INDIA_TIMEZONE)

    attendance = Attendance(
        application_id=application.id,
        attendance_date=today,
        check_in=get_utc_now(),
        status="late" if now > expected_check_in else "present",
        working_hours=Decimal("0.00")
    )

    try:
        db.add(attendance)
        db.commit()
    except Exception:
        db.rollback()
        return RedirectResponse(
            url="/student/attendance?error=attendance_failed",
            status_code=303
        )

    return RedirectResponse(
        url="/student/attendance?success=checked_in",
        status_code=303
    )


@router.post("/attendance/{application_id}/break-start")
def student_attendance_break_start(
    application_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    application = db.query(InternshipApplication).filter(
        InternshipApplication.id == application_id,
        InternshipApplication.student_id == student.id,
        InternshipApplication.status == "selected"
    ).first()

    if not application:
        return RedirectResponse(
            url="/student/attendance?error=not_eligible",
            status_code=303
        )

    attendance = db.query(Attendance).filter(
        Attendance.application_id == application.id,
        Attendance.attendance_date == get_india_now().date()
    ).with_for_update().first()

    if not attendance or not attendance.check_in:
        return RedirectResponse(
            url="/student/attendance?error=check_in_required",
            status_code=303
        )

    if attendance.check_out:
        return RedirectResponse(
            url="/student/attendance?error=already_checked_out",
            status_code=303
        )

    if attendance.break_start:
        return RedirectResponse(
            url="/student/attendance?error=break_already_started",
            status_code=303
        )

    break_start_time = get_utc_now()

    if break_start_time <= attendance.check_in:
        return RedirectResponse(
            url="/student/attendance?error=invalid_time",
            status_code=303
        )

    attendance.break_start = break_start_time

    try:
        db.commit()
    except Exception:
        db.rollback()
        return RedirectResponse(
            url="/student/attendance?error=attendance_failed",
            status_code=303
        )

    return RedirectResponse(
        url="/student/attendance?success=break_started",
        status_code=303
    )


@router.post("/attendance/{application_id}/break-end")
def student_attendance_break_end(
    application_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    application = db.query(InternshipApplication).filter(
        InternshipApplication.id == application_id,
        InternshipApplication.student_id == student.id,
        InternshipApplication.status == "selected"
    ).first()

    if not application:
        return RedirectResponse(
            url="/student/attendance?error=not_eligible",
            status_code=303
        )

    attendance = db.query(Attendance).filter(
        Attendance.application_id == application.id,
        Attendance.attendance_date == get_india_now().date()
    ).with_for_update().first()

    if not attendance or not attendance.check_in:
        return RedirectResponse(
            url="/student/attendance?error=check_in_required",
            status_code=303
        )

    if attendance.check_out:
        return RedirectResponse(
            url="/student/attendance?error=already_checked_out",
            status_code=303
        )

    if not attendance.break_start:
        return RedirectResponse(
            url="/student/attendance?error=break_not_started",
            status_code=303
        )

    if attendance.break_end:
        return RedirectResponse(
            url="/student/attendance?error=break_already_ended",
            status_code=303
        )

    break_end_time = get_utc_now()

    if break_end_time <= attendance.break_start:
        return RedirectResponse(
            url="/student/attendance?error=invalid_time",
            status_code=303
        )

    attendance.break_end = break_end_time

    try:
        db.commit()
    except Exception:
        db.rollback()
        return RedirectResponse(
            url="/student/attendance?error=attendance_failed",
            status_code=303
        )

    return RedirectResponse(
        url="/student/attendance?success=break_ended",
        status_code=303
    )


@router.post("/attendance/{application_id}/check-out")
def student_attendance_check_out(
    application_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    application = db.query(InternshipApplication).filter(
        InternshipApplication.id == application_id,
        InternshipApplication.student_id == student.id,
        InternshipApplication.status == "selected"
    ).first()

    if not application:
        return RedirectResponse(
            url="/student/attendance?error=not_eligible",
            status_code=303
        )

    today = get_india_now().date()

    attendance = db.query(Attendance).filter(
        Attendance.application_id == application.id,
        Attendance.attendance_date == today
    ).with_for_update().first()

    if not attendance or not attendance.check_in:
        return RedirectResponse(
            url="/student/attendance?error=check_in_required",
            status_code=303
        )

    if attendance.check_out:
        return RedirectResponse(
            url="/student/attendance?error=already_checked_out",
            status_code=303
        )

    if attendance.break_start and not attendance.break_end:
        return RedirectResponse(
            url="/student/attendance?error=break_not_ended",
            status_code=303
        )

    check_out_time = get_utc_now()

    elapsed_seconds = (
        check_out_time - attendance.check_in
    ).total_seconds()

    break_seconds = 0

    if attendance.break_start and attendance.break_end:
        break_seconds = (
            attendance.break_end - attendance.break_start
        ).total_seconds()

    working_seconds = elapsed_seconds - break_seconds

    if elapsed_seconds <= 0 or working_seconds <= 0 or break_seconds < 0:
        return RedirectResponse(
            url="/student/attendance?error=invalid_time",
            status_code=303
        )

    attendance.check_out = check_out_time
    attendance.working_hours = Decimal(
        str(round(working_seconds / 3600, 2))
    )

    try:
        db.commit()
    except Exception:
        db.rollback()
        return RedirectResponse(
            url="/student/attendance?error=attendance_failed",
            status_code=303
        )

    return RedirectResponse(
        url="/student/attendance?success=checked_out",
        status_code=303
    )

@router.get("/leave")
def student_leave_requests(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    applications = db.query(InternshipApplication).filter(
        InternshipApplication.student_id == student.id,
        InternshipApplication.status == "selected"
    ).order_by(
        InternshipApplication.applied_at.desc()
    ).all()

    application_ids = [application.id for application in applications]

    leave_requests = []

    if application_ids:
        leave_requests = db.query(LeaveRequest).filter(
            LeaveRequest.application_id.in_(application_ids)
        ).order_by(
            LeaveRequest.leave_date.desc(),
            LeaveRequest.created_at.desc()
        ).all()

    return templates.TemplateResponse(
        request=request,
        name="student_leave.html",
        context={
            "user": user,
            "student": student,
            "applications": applications,
            "leave_requests": leave_requests,
            "today": get_india_now().date()
        }
    )


@router.post("/leave/apply")
def student_apply_leave(
    request: Request,
    application_id: int = Form(...),
    leave_date: date = Form(...),
    duration: str = Form(...),
    reason: str = Form(...),
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    today = get_india_now().date()

    if leave_date < today:
        return RedirectResponse(
            url="/student/leave?error=invalid_date",
            status_code=303
        )

    if duration not in ("full_day", "first_half", "second_half"):
        return RedirectResponse(
            url="/student/leave?error=invalid_duration",
            status_code=303
        )

    reason = reason.strip()

    if not reason:
        return RedirectResponse(
            url="/student/leave?error=reason_required",
            status_code=303
        )

    try:
        application = db.query(InternshipApplication).filter(
            InternshipApplication.id == application_id,
            InternshipApplication.student_id == student.id,
            InternshipApplication.status == "selected"
        ).with_for_update().first()

        if not application:
            return RedirectResponse(
                url="/student/leave?error=invalid_application",
                status_code=303
            )

        existing_request = db.query(LeaveRequest).filter(
            LeaveRequest.application_id == application.id,
            LeaveRequest.leave_date == leave_date,
            LeaveRequest.status.in_(("pending", "approved"))
        ).first()

        if existing_request:
            db.rollback()
            return RedirectResponse(
                url="/student/leave?error=duplicate_request",
                status_code=303
            )

        leave_request = LeaveRequest(
            application_id=application.id,
            leave_date=leave_date,
            duration=duration,
            reason=reason,
            status="pending"
        )

        db.add(leave_request)
        db.commit()

    except Exception:
        db.rollback()
        return RedirectResponse(
            url="/student/leave?error=leave_failed",
            status_code=303
        )

    return RedirectResponse(
        url="/student/leave?success=submitted",
        status_code=303
    )


@router.get("/milestones")
def student_milestones(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    milestones = (
        db.query(InternshipMilestone)
        .join(
            InternshipApplication,
            InternshipMilestone.application_id == InternshipApplication.id
        )
        .filter(
            InternshipApplication.student_id == student.id
        )
        .order_by(
            InternshipMilestone.target_date.asc(),
            InternshipMilestone.created_at.desc()
        )
        .all()
    )

    total_milestones = len(milestones)
    completed_milestones = sum(
        1 for milestone in milestones
        if milestone.status == "completed"
    )

    milestone_completion_percentage = (
        round(completed_milestones / total_milestones * 100, 2)
        if total_milestones else 0
    )

    return templates.TemplateResponse(
        request=request,
        name="student_milestones.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "milestones": milestones,
            "total_milestones": total_milestones,
            "completed_milestones": completed_milestones,
            "milestone_completion_percentage": milestone_completion_percentage
        }
    )

@router.get("/evaluations")
def student_evaluations(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    evaluations = (
        db.query(PerformanceEvaluation)
        .join(
            InternshipApplication,
            PerformanceEvaluation.application_id == InternshipApplication.id
        )
        .filter(
            InternshipApplication.student_id == student.id
        )
        .order_by(
            PerformanceEvaluation.created_at.desc()
        )
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="student_evaluations.html",
        context={
            "request": request,
            "user": user,
            "student": student,
            "evaluations": evaluations
        }
    )