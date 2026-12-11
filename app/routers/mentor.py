
from datetime import date

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import (
    User,
    StudentProfile,
    MentorProfile,
    MentorAssignment,
    InternshipApplication,
    Internship,
    Task
)


router = APIRouter(
    prefix="/mentor",
    tags=["Mentor"]
)

templates = Jinja2Templates(directory="app/templates")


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
            "total_students": len(applications),
            "active_internships": active_internships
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

    return templates.TemplateResponse(
        request=request,
        name="mentor_students.html",
        context={
            "request": request,
            "user": user,
            "mentor": mentor,
            "applications": applications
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
