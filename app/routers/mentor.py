from datetime import date
from pathlib import Path
from app.services.time_service import get_utc_now, format_india_time

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse, FileResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from app.config import settings

from app.database import get_db
from app.models import (
    User,
    StudentProfile,
    MentorProfile,
    MentorAssignment,
    InternshipApplication,
    Internship,
    Task,
    Attendance,
    DailyWorkReport
)


router = APIRouter(
    prefix="/mentor",
    tags=["Mentor"]
)

templates = Jinja2Templates(directory="app/templates")
templates.env.filters["india_time"] = format_india_time


def get_mentor_access(request: Request, db: Session):
    user_id = request.session.get("user_id")

    if not user_id:
        return RedirectResponse("/login", status_code=303)

    user = db.query(User).filter(
        User.id == user_id,
        User.role == "mentor",
        User.is_active.is_(True)
    ).first()

    if not user:
        request.session.clear()
        return RedirectResponse(
            "/login?error=session_expired",
            status_code=303
        )

    mentor = db.query(MentorProfile).filter(
        MentorProfile.user_id == user.id
    ).first()

    if not mentor:
        return RedirectResponse(
            "/dashboard?error=mentor_profile_missing",
            status_code=303
        )

    return user, mentor


def get_assigned_applications(db: Session, mentor_id: int):
    return (
        db.query(InternshipApplication)
        .join(
            MentorAssignment,
            MentorAssignment.application_id == InternshipApplication.id
        )
        .options(
            joinedload(
                InternshipApplication.student
            ).joinedload(
                StudentProfile.user
            ),
            joinedload(InternshipApplication.internship),
            joinedload(InternshipApplication.resume)
        )
        .filter(MentorAssignment.mentor_id == mentor_id)
        .order_by(InternshipApplication.applied_at.desc())
        .all()
    )


def get_mentor_progress(db: Session, mentor_id: int, applications):
    today = date.today()
    student_progress = {}

    for application in applications:
        student_id = application.student.id

        if student_id not in student_progress:
            student_progress[student_id] = {
                "student_id": student_id,
                "total_tasks": 0,
                "assigned": 0,
                "in_progress": 0,
                "submitted": 0,
                "completed": 0,
                "overdue": 0,
                "completion_percentage": 0
            }

    application_students = {
        application.id: application.student.id
        for application in applications
    }

    tasks = db.query(Task).filter(
        Task.mentor_id == mentor_id
    ).all()

    summary = {
        "total_students": len(student_progress),
        "total_tasks": 0,
        "assigned": 0,
        "in_progress": 0,
        "submitted": 0,
        "completed": 0,
        "overdue": 0
    }

    for task in tasks:
        student_id = application_students.get(task.application_id)

        if student_id is None:
            continue

        progress = student_progress[student_id]
        progress["total_tasks"] += 1
        summary["total_tasks"] += 1

        if task.status in {"assigned", "in_progress", "submitted", "completed"}:
            progress[task.status] += 1
            summary[task.status] += 1

        if task.status != "completed" and task.due_date < today:
            progress["overdue"] += 1
            summary["overdue"] += 1

    for progress in student_progress.values():
        total = progress["total_tasks"]

        if total:
            progress["completion_percentage"] = round(
                progress["completed"] / total * 100
            )

    return summary, student_progress


def get_mentor_analytics(db: Session, mentor_id: int):
    today = date.today()

    tasks = db.query(Task).filter(
        Task.mentor_id == mentor_id
    ).all()

    total_tasks = len(tasks)
    completed = sum(task.status == "completed" for task in tasks)
    assigned = sum(task.status == "assigned" for task in tasks)
    in_progress = sum(task.status == "in_progress" for task in tasks)
    submitted = sum(task.status == "submitted" for task in tasks)

    on_time = sum(
        task.submitted_at is not None
        and task.submitted_at.date() <= task.due_date
        for task in tasks
    )

    late = sum(
        task.submitted_at is not None
        and task.submitted_at.date() > task.due_date
        for task in tasks
    )

    overdue = sum(
        task.status != "completed"
        and task.due_date < today
        for task in tasks
    )

    completion_rate = round(
        completed / total_tasks * 100
    ) if total_tasks else 0

    submission_count = on_time + late

    on_time_rate = round(
        on_time / submission_count * 100
    ) if submission_count else 0

    status_distribution = {
        "assigned": assigned,
        "in_progress": in_progress,
        "submitted": submitted,
        "completed": completed
    }

    return {
        "total_tasks": total_tasks,
        "completed": completed,
        "assigned": assigned,
        "in_progress": in_progress,
        "submitted": submitted,
        "overdue": overdue,
        "on_time": on_time,
        "late": late,
        "completion_rate": completion_rate,
        "on_time_rate": on_time_rate,
        "status_distribution": status_distribution
    }


def get_student_performance(db: Session, mentor_id: int, applications):
    today = date.today()
    student_performance = {}

    application_students = {}

    for application in applications:
        student = application.student
        student_id = student.id

        application_students[application.id] = student_id

        if student_id not in student_performance:
            student_performance[student_id] = {
                "student_id": student_id,
                "student_name": student.user.full_name,
                "email": student.user.email,
                "internships": set(),
                "total_tasks": 0,
                "completed": 0,
                "assigned": 0,
                "in_progress": 0,
                "submitted": 0,
                "overdue": 0,
                "on_time": 0,
                "late": 0,
                "pending": 0,
                "completion_percentage": 0,
                "on_time_rate": 0
            }

        if application.internship:
            student_performance[student_id]["internships"].add(
                application.internship.title
            )

    tasks = db.query(Task).filter(
        Task.mentor_id == mentor_id
    ).all()

    for task in tasks:
        student_id = application_students.get(task.application_id)

        if student_id is None:
            continue

        progress = student_performance[student_id]
        progress["total_tasks"] += 1

        if task.status in {"assigned", "in_progress", "submitted", "completed"}:
            progress[task.status] += 1

        if task.status != "completed" and task.due_date < today:
            progress["overdue"] += 1

        if task.submitted_at is not None:
            if task.submitted_at.date() <= task.due_date:
                progress["on_time"] += 1
            else:
                progress["late"] += 1

    for progress in student_performance.values():
        total = progress["total_tasks"]
        submissions = progress["on_time"] + progress["late"]

        progress["pending"] = total - progress["completed"]
        progress["internships"] = sorted(progress["internships"])

        if total:
            progress["completion_percentage"] = round(
                progress["completed"] / total * 100
            )

        if submissions:
            progress["on_time_rate"] = round(
                progress["on_time"] / submissions * 100
            )

    return sorted(
        student_performance.values(),
        key=lambda item: item["student_name"].lower()
    )

@router.get("/dashboard")
def mentor_dashboard(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    applications = get_assigned_applications(db, mentor.id)

    summary, student_progress = get_mentor_progress(
      db,
      mentor.id,
      applications
    )

    active_internships = len({
        application.internship_id
        for application in applications
        if application.internship
        and application.internship.status == "open"
    })

    return templates.TemplateResponse(
        request=request,
        name="mentor_dashboard.html",
        context={
        "request": request,
        "user": user,
        "mentor": mentor,
        "applications": applications,
        "total_students": summary["total_students"],
        "active_internships": active_internships,
        "progress_summary": summary,
        "student_progress": student_progress.values()
        }
    )


@router.get("/analytics")
def mentor_analytics(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    applications = get_assigned_applications(db, mentor.id)
    analytics = get_mentor_analytics(db, mentor.id)

    student_performance = get_student_performance(
        db,
        mentor.id,
        applications
    )

    return templates.TemplateResponse(
        request=request,
        name="mentor_analytics.html",
        context={
            "request": request,
            "user": user,
            "mentor": mentor,
            "analytics": analytics,
            "student_performance": student_performance
        }
    )

@router.get("/students")
def mentor_students(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    applications = get_assigned_applications(db, mentor.id)
    summary, student_progress = get_mentor_progress(
    db,
    mentor.id,
    applications
    )

    return templates.TemplateResponse(
        request=request,
        name="mentor_students.html",
        context={
            "request": request,
            "user": user,
            "mentor": mentor,
            "applications": applications,
            "progress_summary": summary,
            "student_progress": student_progress
        }
    )


@router.get("/tasks")
def mentor_tasks(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    tasks = (
        db.query(Task)
        .options(
            joinedload(Task.application)
            .joinedload(InternshipApplication.student)
            .joinedload(StudentProfile.user),
            joinedload(Task.application)
            .joinedload(InternshipApplication.internship)
        )
        .filter(Task.mentor_id == mentor.id)
        .order_by(Task.due_date.asc(), Task.created_at.desc())
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="mentor_tasks.html",
        context={
            "request": request,
            "user": user,
            "mentor": mentor,
            "tasks": tasks,
            "success": request.query_params.get("success"),
            "error": request.query_params.get("error")
        }
    )


@router.get("/tasks/new")
def new_mentor_task(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    applications = get_assigned_applications(db, mentor.id)

    return templates.TemplateResponse(
        request=request,
        name="mentor_task_form.html",
        context={
            "request": request,
            "user": user,
            "mentor": mentor,
            "applications": applications,
            "today": date.today().isoformat(),
            "error": request.query_params.get("error")
        }
    )


@router.post("/tasks/new")
def create_mentor_task(
    request: Request,
    application_id: int = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    priority: str = Form("medium"),
    due_date: date = Form(...),
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    title = title.strip()
    description = description.strip()
    priority = priority.lower().strip()

    if not title or not description:
        return RedirectResponse(
            "/mentor/tasks/new?error=required_fields",
            status_code=303
        )

    if len(title) > 200:
        return RedirectResponse(
            "/mentor/tasks/new?error=title_too_long",
            status_code=303
        )

    if priority not in {"low", "medium", "high"}:
        return RedirectResponse(
            "/mentor/tasks/new?error=invalid_priority",
            status_code=303
        )

    if due_date < date.today():
        return RedirectResponse(
            "/mentor/tasks/new?error=past_due_date",
            status_code=303
        )

    assignment = db.query(MentorAssignment).filter(
        MentorAssignment.mentor_id == mentor.id,
        MentorAssignment.application_id == application_id
    ).first()

    if not assignment:
        return RedirectResponse(
            "/mentor/tasks/new?error=invalid_student",
            status_code=303
        )

    task = Task(
        application_id=application_id,
        mentor_id=mentor.id,
        title=title,
        description=description,
        priority=priority,
        due_date=due_date,
        status="assigned"
    )

    try:
        db.add(task)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return RedirectResponse(
        "/mentor/tasks?success=created",
        status_code=303
    )


@router.get("/tasks/{task_id}")
def mentor_task_review(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    task = (
        db.query(Task)
        .options(
            joinedload(Task.application)
            .joinedload(InternshipApplication.student)
            .joinedload(StudentProfile.user),
            joinedload(Task.application)
            .joinedload(InternshipApplication.internship)
        )
        .filter(
            Task.id == task_id,
            Task.mentor_id == mentor.id
        )
        .first()
    )

    if not task:
        return RedirectResponse(
            "/mentor/tasks?error=task_not_found",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="mentor_task_review.html",
        context={
            "request": request,
            "user": user,
            "mentor": mentor,
            "task": task,
            "success": request.query_params.get("success"),
            "error": request.query_params.get("error")
        }
    )


@router.get("/tasks/{task_id}/download")
def download_mentor_task_submission(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    task = (
        db.query(Task)
        .options(
            joinedload(Task.application)
            .joinedload(InternshipApplication.student)
        )
        .filter(
            Task.id == task_id,
            Task.mentor_id == mentor.id
        )
        .first()
    )

    if not task or not task.submission_file_path:
        return RedirectResponse(
            f"/mentor/tasks/{task_id}?error=file_not_found",
            status_code=303
        )

    student_directory = (
        settings.UPLOAD_DIR
        / "task_submissions"
        / str(task.application.student.id)
    ).resolve()

    file_path = Path(task.submission_file_path).resolve()

    if not file_path.is_relative_to(student_directory) or not file_path.is_file():
        return RedirectResponse(
            f"/mentor/tasks/{task_id}?error=invalid_path",
            status_code=303
        )

    return FileResponse(
        path=str(file_path),
        filename=task.submission_file_name or file_path.name
    )


@router.post("/tasks/{task_id}/complete")
def complete_mentor_task(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    task = db.query(Task).filter(
        Task.id == task_id,
        Task.mentor_id == mentor.id
    ).first()

    if not task:
        return RedirectResponse(
            "/mentor/tasks?error=task_not_found",
            status_code=303
        )

    if task.status != "submitted":
        return RedirectResponse(
            f"/mentor/tasks/{task_id}?error=not_submitted",
            status_code=303
        )

    task.status = "completed"
    db.commit()

    return RedirectResponse(
        f"/mentor/tasks/{task_id}?success=completed",
        status_code=303
    )
@router.get("/attendance")
def mentor_attendance(
    request: Request,
    db: Session = Depends(get_db),
    student_id: str | None = None,
    attendance_date: str | None = None
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    selected_student_id = None
    selected_date = None

    if student_id:
        try:
            selected_student_id = int(student_id)
        except ValueError:
            selected_student_id = None

    if attendance_date:
        try:
            selected_date = date.fromisoformat(attendance_date)
        except ValueError:
            selected_date = None

    applications = get_assigned_applications(db, mentor.id)
    application_ids = [application.id for application in applications]

    students = {}
    for application in applications:
        if application.student:
            students[application.student_id] = (
                application.student.user.full_name
                if application.student.user
                else "Student"
            )

    filtered_application_ids = application_ids

    if selected_student_id is not None:
        filtered_application_ids = [
            application.id
            for application in applications
            if application.student_id == selected_student_id
        ]

    attendance_records = []

    if filtered_application_ids:
        query = db.query(Attendance).filter(
            Attendance.application_id.in_(filtered_application_ids)
        )

        if selected_date:
            query = query.filter(
                Attendance.attendance_date == selected_date
            )

        attendance_records = (
            query.order_by(
                Attendance.attendance_date.desc(),
                Attendance.created_at.desc()
            ).all()
        )

    total_records = len(attendance_records)
    present_count = sum(
        1 for record in attendance_records
        if record.status == "present"
    )
    absent_count = sum(
        1 for record in attendance_records
        if record.status == "absent"
    )
    late_count = sum(
        1 for record in attendance_records
        if record.status == "late"
    )
    half_day_count = sum(
        1 for record in attendance_records
        if record.status == "half_day"
    )

    application_lookup = {
        application.id: application
        for application in applications
    }

    return templates.TemplateResponse(
        request=request,
        name="mentor_attendance.html",
        context={
            "request": request,
            "user": user,
            "mentor": mentor,
            "applications": applications,
            "students": students,
            "attendance_records": attendance_records,
            "application_lookup": application_lookup,
            "total_records": total_records,
            "present_count": present_count,
            "absent_count": absent_count,
            "late_count": late_count,
            "half_day_count": half_day_count,
            "selected_student_id": selected_student_id,
            "selected_attendance_date": (
                selected_date.isoformat()
                if selected_date else ""
            )
        }
    )


@router.get("/reports")
def mentor_daily_reports(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    reports = (
        db.query(DailyWorkReport)
        .join(
            InternshipApplication,
            DailyWorkReport.application_id == InternshipApplication.id
        )
        .join(
            MentorAssignment,
            MentorAssignment.application_id == InternshipApplication.id
        )
        .options(
            joinedload(DailyWorkReport.application).joinedload(
                InternshipApplication.student
            ).joinedload(StudentProfile.user),
            joinedload(DailyWorkReport.application).joinedload(
                InternshipApplication.internship
            )
        )
        .filter(MentorAssignment.mentor_id == mentor.id)
        .order_by(
            DailyWorkReport.report_date.desc(),
            DailyWorkReport.submitted_at.desc()
        )
        .all()
    )

    return templates.TemplateResponse(
        request=request,
        name="mentor_daily_reports.html",
        context={
            "request": request,
            "user": user,
            "mentor": mentor,
            "reports": reports,
            "total_reports": len(reports),
            "pending_reports": sum(
                1 for report in reports if report.status == "submitted"
            ),
            "reviewed_reports": sum(
                1 for report in reports if report.status == "reviewed"
            ),
            "revision_reports": sum(
                1 for report in reports if report.status == "needs_revision"
            )
        }
    )


@router.get("/reports/{report_id}")
def mentor_daily_report_details(
    report_id: int,
    request: Request,
    db: Session = Depends(get_db),
    error: str | None = None,
    success: str | None = None
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    report = (
        db.query(DailyWorkReport)
        .join(
            InternshipApplication,
            DailyWorkReport.application_id == InternshipApplication.id
        )
        .join(
            MentorAssignment,
            MentorAssignment.application_id == InternshipApplication.id
        )
        .options(
            joinedload(DailyWorkReport.application).joinedload(
                InternshipApplication.student
            ).joinedload(StudentProfile.user),
            joinedload(DailyWorkReport.application).joinedload(
                InternshipApplication.internship
            )
        )
        .filter(
            DailyWorkReport.id == report_id,
            MentorAssignment.mentor_id == mentor.id
        )
        .first()
    )

    if not report:
        return RedirectResponse(
            "/mentor/reports?error=not_found",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="mentor_daily_report_review.html",
        context={
            "request": request,
            "user": user,
            "mentor": mentor,
            "report": report,
            "error": error,
            "success": success
        }
    )


@router.post("/reports/{report_id}/review")
def review_daily_report(
    report_id: int,
    request: Request,
    status: str = Form(...),
    mentor_feedback: str = Form(""),
    db: Session = Depends(get_db)
):
    access = get_mentor_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, mentor = access

    report = (
        db.query(DailyWorkReport)
        .join(
            InternshipApplication,
            DailyWorkReport.application_id == InternshipApplication.id
        )
        .join(
            MentorAssignment,
            MentorAssignment.application_id == InternshipApplication.id
        )
        .filter(
            DailyWorkReport.id == report_id,
            MentorAssignment.mentor_id == mentor.id
        )
        .first()
    )

    if not report:
        return RedirectResponse(
            "/mentor/reports?error=not_found",
            status_code=303
        )

    if report.status != "submitted":
        return RedirectResponse(
            f"/mentor/reports/{report_id}?error=already_reviewed",
            status_code=303
        )

    if status not in ("reviewed", "needs_revision"):
        return RedirectResponse(
            f"/mentor/reports/{report_id}?error=invalid_status",
            status_code=303
        )

    feedback = mentor_feedback.strip()

    if status == "needs_revision" and not feedback:
        return RedirectResponse(
            f"/mentor/reports/{report_id}?error=feedback_required",
            status_code=303
        )

    report.status = status
    report.mentor_feedback = feedback or None
    report.reviewed_at = get_utc_now()

    db.commit()

    return RedirectResponse(
        f"/mentor/reports/{report_id}?success=reviewed",
        status_code=303
    )
