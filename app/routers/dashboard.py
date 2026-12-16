from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    User,
    InternshipApplication,
    Task,
    Attendance,
    DailyWorkReport,
    WeeklyWorkReport,
    InternshipMilestone
)
from app.services.time_service import INDIA_TIMEZONE
from app.services.progress_service import (
    calculate_application_attendance_progress
)


router = APIRouter(tags=["Dashboard"])

templates = Jinja2Templates(directory="app/templates")


def get_student_progress(db: Session, student_id: int):
    today = datetime.now(INDIA_TIMEZONE).date()

    applications = db.query(InternshipApplication).filter(
        InternshipApplication.student_id == student_id,
        InternshipApplication.status == "selected"
    ).all()

    application_ids = [
        application.id
        for application in applications
    ]

    progress = {
        "has_selected_applications": bool(application_ids),
        "selected_applications": len(application_ids),
        "total_tasks": 0,
        "completed_tasks": 0,
        "task_completion_percentage": 0,
        "total_milestones": 0,
        "completed_milestones": 0,
        "milestone_completion_percentage": 0,
        "daily_reports": {
            "submitted": 0,
            "reviewed": 0,
            "needs_revision": 0
        },
        "weekly_reports": {
            "submitted": 0,
            "reviewed": 0,
            "needs_revision": 0
        },
        "attendance_progress_available": False,
        "attendance_not_started": False,
        "attendance_expected_hours": 0,
        "attendance_fulfilled_hours": 0,
        "attendance_completion_percentage": 0,
        "late_days": 0
    }

    if not application_ids:
        return progress

    tasks = db.query(Task).filter(
        Task.application_id.in_(application_ids)
    ).all()

    progress["total_tasks"] = len(tasks)
    progress["completed_tasks"] = sum(
        task.status == "completed"
        for task in tasks
    )

    if tasks:
        progress["task_completion_percentage"] = round(
            progress["completed_tasks"] / len(tasks) * 100
        )

    milestones = db.query(InternshipMilestone).filter(
        InternshipMilestone.application_id.in_(application_ids)
    ).all()

    progress["total_milestones"] = len(milestones)
    progress["completed_milestones"] = sum(
        milestone.status == "completed"
        for milestone in milestones
    )

    if milestones:
        progress["milestone_completion_percentage"] = round(
            progress["completed_milestones"] / len(milestones) * 100
        )

    daily_reports = db.query(DailyWorkReport).filter(
        DailyWorkReport.application_id.in_(application_ids)
    ).all()

    for report in daily_reports:
        if report.status in progress["daily_reports"]:
            progress["daily_reports"][report.status] += 1

    weekly_reports = db.query(WeeklyWorkReport).filter(
        WeeklyWorkReport.application_id.in_(application_ids)
    ).all()

    for report in weekly_reports:
        if report.status in progress["weekly_reports"]:
            progress["weekly_reports"][report.status] += 1

    attendance_results = [
        calculate_application_attendance_progress(
            db,
            application,
            today
        )
        for application in applications
    ]

    available_results = [
        result
        for result in attendance_results
        if result["attendance_progress_available"]
    ]

    progress["attendance_not_started"] = any(
        result["attendance_not_started"]
        for result in attendance_results
    )

    if available_results:
        expected_hours = sum(
            result["attendance_expected_hours"]
            for result in available_results
        )

        fulfilled_hours = sum(
            result["attendance_fulfilled_hours"]
            for result in available_results
        )

        progress["attendance_progress_available"] = True
        progress["attendance_expected_hours"] = round(
            expected_hours,
            2
        )
        progress["attendance_fulfilled_hours"] = round(
            fulfilled_hours,
            2
        )
        progress["attendance_completion_percentage"] = (
            round(min(fulfilled_hours / expected_hours * 100, 100))
            if expected_hours
            else 0
        )
        progress["late_days"] = sum(
            result["late_days"]
            for result in available_results
        )

    return progress


@router.get("/dashboard")
def dashboard(
    request: Request,
    db: Session = Depends(get_db)
):
    user_id = request.session.get("user_id")

    if not user_id:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if not user or not user.is_active:
        request.session.clear()

        return RedirectResponse(
            url="/login?error=session_expired",
            status_code=303
        )

    profile = None
    student_progress = None

    if user.role == "student":
        profile = user.student_profile

        if profile:
            student_progress = get_student_progress(
                db,
                profile.id
            )

    elif user.role == "company":
        profile = user.company_profile

    elif user.role == "mentor":
        profile = user.mentor_profile

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "request": request,
            "user": user,
            "profile": profile,
            "role": user.role,
            "student_progress": student_progress
        }
    )
