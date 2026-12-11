from io import BytesIO
from pathlib import Path
from uuid import uuid4

import fitz
from docx import Document

from fastapi import UploadFile, File
from fastapi.responses import FileResponse

from app.config import settings
from datetime import date

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    User,
    StudentProfile,
    CompanyProfile,
    Internship,
    InternshipApplication,
    Resume
)
from app.services.ai_resume_service import analyze_resume
from app.services.skill_match_service import analyze_resume_skill_match

router = APIRouter(prefix="/student", tags=["Student"])

templates = Jinja2Templates(directory="app/templates")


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

@router.get("/internships")
def student_internships(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_student_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, student = access

    internships = (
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
        "applied_ids": applied_ids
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