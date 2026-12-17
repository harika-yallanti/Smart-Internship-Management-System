from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import FileResponse, RedirectResponse
from app.services.template_service import templates
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    User,
    CompanyProfile,
    Internship,
    InternshipApplication,
    Resume
)
from app.services.skill_match_service import analyze_resume_skill_match
from app.services.notification_service import create_notification

from sqlalchemy import or_
from app.models import (
    User,
    StudentProfile,
    CompanyProfile,
    Internship,
    InternshipApplication,
    Resume,
    MentorProfile,
    MentorAssignment
)

router = APIRouter(prefix="/company", tags=["Company"])




def get_company_access(request: Request, db: Session):
    user_id = request.session.get("user_id")

    if not user_id:
        return RedirectResponse("/login", status_code=303)

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if not user or not user.is_active:
        request.session.clear()
        return RedirectResponse(
            "/login?error=session_expired",
            status_code=303
        )

    if user.role != "company":
        return RedirectResponse("/dashboard", status_code=303)

    company = db.query(CompanyProfile).filter(
        CompanyProfile.user_id == user.id
    ).first()

    if not company:
        return RedirectResponse("/dashboard", status_code=303)

    return user, company


@router.get("/internships")
def company_internships(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    internships = db.query(Internship).filter(
        Internship.company_id == company.id
    ).order_by(
        Internship.created_at.desc()
    ).all()

    return templates.TemplateResponse(
        request=request,
        name="company_internships.html",
        context={
            "request": request,
            "user": user,
            "company": company,
            "internships": internships
        }
    )


@router.get("/internships/new")
def new_internship_page(
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    if not company.is_approved:
        return RedirectResponse(
            "/company/internships?error=approval_required",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="company_internship_form.html",
        context={
            "request": request,
            "user": user,
            "company": company,
            "internship": None,
            "page_title": "Post an Internship",
            "form_action": "/company/internships/new"
        }
    )


@router.post("/internships/new")
def create_internship(
    request: Request,
    title: str = Form(...),
    description: str = Form(...),
    requirements: str = Form(""),
    required_skills: str = Form(""),
    location: str = Form(""),
    internship_type: str = Form(""),
    duration_months: int = Form(1),
    stipend: Decimal = Form(0),
    openings: int = Form(1),
    application_deadline: date | None = Form(None),
    start_date: date | None = Form(None),
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    if not company.is_approved:
        return RedirectResponse(
            "/company/internships?error=approval_required",
            status_code=303
        )

    if duration_months < 1 or openings < 1 or stipend < 0:
        return RedirectResponse(
            "/company/internships?error=invalid_values",
            status_code=303
        )

    skills = [
        skill.strip()
        for skill in required_skills.split(",")
        if skill.strip()
    ]

    internship = Internship(
        company_id=company.id,
        title=title.strip(),
        description=description.strip(),
        requirements=requirements.strip(),
        required_skills=skills,
        location=location.strip(),
        internship_type=internship_type.strip(),
        duration_months=duration_months,
        stipend=stipend,
        openings=openings,
        application_deadline=application_deadline,
        start_date=start_date,
        status="open"
    )

    db.add(internship)
    db.commit()

    return RedirectResponse(
        "/company/internships?created=1",
        status_code=303
    )


@router.get("/internships/{internship_id}/edit")
def edit_internship_page(
    internship_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    internship = db.query(Internship).filter(
        Internship.id == internship_id,
        Internship.company_id == company.id
    ).first()

    if not internship:
        return RedirectResponse(
            "/company/internships?error=internship_not_found",
            status_code=303
        )

    if not company.is_approved:
        return RedirectResponse(
            "/company/internships?error=approval_required",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="company_internship_form.html",
        context={
            "request": request,
            "user": user,
            "company": company,
            "internship": internship,
            "page_title": "Edit Internship",
            "form_action": f"/company/internships/{internship.id}/edit"
        }
    )


@router.post("/internships/{internship_id}/edit")
def update_internship(
    internship_id: int,
    request: Request,
    title: str = Form(...),
    description: str = Form(...),
    requirements: str = Form(""),
    required_skills: str = Form(""),
    location: str = Form(""),
    internship_type: str = Form(""),
    duration_months: int = Form(1),
    stipend: Decimal = Form(0),
    openings: int = Form(1),
    application_deadline: date | None = Form(None),
    start_date: date | None = Form(None),
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    if not company.is_approved:
        return RedirectResponse(
            "/company/internships?error=approval_required",
            status_code=303
        )

    internship = db.query(Internship).filter(
        Internship.id == internship_id,
        Internship.company_id == company.id
    ).first()

    if not internship:
        return RedirectResponse(
            "/company/internships?error=internship_not_found",
            status_code=303
        )

    if duration_months < 1 or openings < 1 or stipend < 0:
        return RedirectResponse(
            "/company/internships?error=invalid_values",
            status_code=303
        )

    internship.title = title.strip()
    internship.description = description.strip()
    internship.requirements = requirements.strip()
    internship.required_skills = [
        skill.strip()
        for skill in required_skills.split(",")
        if skill.strip()
    ]
    internship.location = location.strip()
    internship.internship_type = internship_type.strip()
    internship.duration_months = duration_months
    internship.stipend = stipend
    internship.openings = openings
    internship.application_deadline = application_deadline
    internship.start_date = start_date

    db.commit()

    return RedirectResponse(
        "/company/internships?updated=1",
        status_code=303
    )


@router.post("/internships/{internship_id}/status")
def update_company_internship_status(
    internship_id: int,
    request: Request,
    status: str = Form(...),
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    if not company.is_approved:
        return RedirectResponse(
            "/company/internships?error=approval_required",
            status_code=303
        )

    if status not in ("open", "closed"):
        return RedirectResponse(
            "/company/internships?error=invalid_status",
            status_code=303
        )

    internship = db.query(Internship).filter(
        Internship.id == internship_id,
        Internship.company_id == company.id
    ).first()

    if not internship:
        return RedirectResponse(
            "/company/internships?error=internship_not_found",
            status_code=303
        )

    internship.status = status
    db.commit()

    return RedirectResponse(
        "/company/internships?status_updated=1",
        status_code=303
    )


@router.get("/applications")
def company_applications(
    request: Request,
    search: str = "",
    status: str = "",
    internship_id: str = "",
    sort_by: str = "",
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    internships = (
        db.query(Internship)
        .filter(Internship.company_id == company.id)
        .order_by(Internship.title.asc())
        .all()
    )

    all_applications = (
        db.query(InternshipApplication)
        .join(
            Internship,
            InternshipApplication.internship_id == Internship.id
        )
        .filter(Internship.company_id == company.id)
        .all()
    )

    application_stats = {
        "total": len(all_applications),
        "applied": 0,
        "under_review": 0,
        "shortlisted": 0,
        "selected": 0,
        "rejected": 0
    }

    for application in all_applications:
        application_status = (
            application.status or "applied"
        ).lower()

        if application_status in application_stats:
            application_stats[application_status] += 1

    valid_statuses = {
        "applied",
        "under_review",
        "shortlisted",
        "selected",
        "rejected",
        "withdrawn"
    }

    selected_status = status.strip().lower()

    if selected_status not in valid_statuses:
        selected_status = ""

    query = (
        db.query(InternshipApplication)
        .join(
            Internship,
            InternshipApplication.internship_id == Internship.id
        )
        .join(
            StudentProfile,
            InternshipApplication.student_id == StudentProfile.id
        )
        .join(
            User,
            StudentProfile.user_id == User.id
        )
        .filter(Internship.company_id == company.id)
    )

    search_text = search.strip()

    if search_text:
        search_pattern = f"%{search_text}%"

        query = query.filter(
            or_(
                User.full_name.ilike(search_pattern),
                User.email.ilike(search_pattern)
            )
        )

    if selected_status:
        query = query.filter(
            InternshipApplication.status == selected_status
        )

    selected_internship_id = None

    valid_sort_options = {
       "match_high",
       "match_low"
    }
    if sort_by not in valid_sort_options:
        sort_by = ""

    if internship_id.strip():
        try:
            selected_internship_id = int(internship_id)
        except ValueError:
            selected_internship_id = None

    if selected_internship_id is not None:
        query = query.filter(
            InternshipApplication.internship_id == selected_internship_id
        )

    applications = (
        query
        .order_by(InternshipApplication.applied_at.desc())
        .all()
    )

    for application in applications:
        resume_text = (
            application.resume.extracted_text
            if application.resume and application.resume.extracted_text
            else ""
        )

        application.resume_match = analyze_resume_skill_match(
            resume_text,
            application.internship.required_skills
        )

    if sort_by == "match_high":
        applications.sort(
            key=lambda application: (
                application.resume_match["score"] is None,
                -(application.resume_match["score"] or 0)
            )
        )

    elif sort_by == "match_low":
        applications.sort(
            key=lambda application: (
                application.resume_match["score"] is None,
                application.resume_match["score"] or 0
            )
        )

        
    mentors = (
        db.query(MentorProfile)
        .join(User, MentorProfile.user_id == User.id)
        .filter(
            MentorProfile.company_id == company.id,
            User.role == "mentor",
            User.is_active.is_(True)
        )
        .order_by(User.full_name.asc())
        .all()
    )

    application_ids = [
        application.id
        for application in applications
    ]

    assignments = {}

    if application_ids:
        existing_assignments = db.query(MentorAssignment).filter(
            MentorAssignment.application_id.in_(application_ids)
        ).all()

        assignments = {
            assignment.application_id: assignment
            for assignment in existing_assignments
        }

    for application in applications:
        application.mentor_assignment = assignments.get(
            application.id
        )
    
    return templates.TemplateResponse(
        request=request,
        name="company_applications.html",
        context={
            "request": request,
            "user": user,
            "company": company,
            "applications": applications,
            "mentors": mentors,
            "application_stats": application_stats,
            "internships": internships,
            "search": search_text,
            "selected_status": selected_status,
            "sort_by": sort_by,
            "selected_internship_id": selected_internship_id
        }
    )

@router.get("/applications/{application_id}/resume")
def download_application_resume(
    application_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    application = (
        db.query(InternshipApplication)
        .join(
            Internship,
            InternshipApplication.internship_id == Internship.id
        )
        .filter(
            InternshipApplication.id == application_id,
            Internship.company_id == company.id
        )
        .first()
    )

    if not application or not application.resume:
        return RedirectResponse(
            "/company/applications?error=resume_not_found",
            status_code=303
        )

    resume = application.resume

    if resume.student_id != application.student_id:
        return RedirectResponse(
            "/company/applications?error=resume_not_found",
            status_code=303
        )

    upload_root = settings.UPLOAD_DIR.resolve()
    file_path = Path(resume.file_path).resolve()

    if not file_path.is_relative_to(upload_root):
        return RedirectResponse(
            "/company/applications?error=resume_invalid_path",
            status_code=303
        )

    if not file_path.is_file():
        return RedirectResponse(
            "/company/applications?error=resume_file_missing",
            status_code=303
        )

    return FileResponse(
        path=file_path,
        filename=resume.file_name
    )


@router.post("/applications/{application_id}/status")
def update_application_status(
    application_id: int,
    request: Request,
    status: str = Form(...),
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    allowed_statuses = {
        "under_review",
        "shortlisted",
        "selected",
        "rejected"
    }

    if status not in allowed_statuses:
        return RedirectResponse(
            "/company/applications?error=invalid_status",
            status_code=303
        )

    application = (
        db.query(InternshipApplication)
        .join(
            Internship,
            InternshipApplication.internship_id == Internship.id
        )
        .filter(
            InternshipApplication.id == application_id,
            Internship.company_id == company.id
        )
        .first()
    )

    if not application:
        return RedirectResponse(
            "/company/applications?error=application_not_found",
            status_code=303
        )

    if not company.is_approved:
        return RedirectResponse(
            "/company/applications?error=approval_required",
            status_code=303
        )

    previous_status = application.status
    application.status = status

    if previous_status != status:
        create_notification(
            db=db,
            user_id=application.student.user.id,
            title="Application Status Updated",
            message=f"Your application status has been updated to {status.replace('_', ' ')}.",
            notification_type="application",
            action_url="/student/applications"
        )

    db.commit()

    return RedirectResponse(
        "/company/applications?updated=1",
        status_code=303
    )


@router.post("/applications/{application_id}/mentor")
def assign_application_mentor(
    application_id: int,
    request: Request,
    mentor_id: int = Form(...),
    db: Session = Depends(get_db)
):
    access = get_company_access(request, db)

    if isinstance(access, RedirectResponse):
        return access

    user, company = access

    if not company.is_approved:
        return RedirectResponse(
            "/company/applications?error=approval_required",
            status_code=303
        )

    application = (
        db.query(InternshipApplication)
        .join(
            Internship,
            InternshipApplication.internship_id == Internship.id
        )
        .filter(
            InternshipApplication.id == application_id,
            Internship.company_id == company.id
        )
        .first()
    )

    if not application:
        return RedirectResponse(
            "/company/applications?error=application_not_found",
            status_code=303
        )

    if application.status != "selected":
        return RedirectResponse(
            "/company/applications?error=mentor_requires_selection",
            status_code=303
        )

    mentor = (
        db.query(MentorProfile)
        .join(User, MentorProfile.user_id == User.id)
        .filter(
            MentorProfile.id == mentor_id,
            MentorProfile.company_id == company.id,
            User.role == "mentor",
            User.is_active.is_(True)
        )
        .first()
    )

    if not mentor:
        return RedirectResponse(
            "/company/applications?error=invalid_mentor",
            status_code=303
        )

    assignment = db.query(MentorAssignment).filter(
        MentorAssignment.application_id == application.id
    ).first()

    previous_mentor_id = assignment.mentor_id if assignment else None

    if assignment:
        assignment.mentor_id = mentor.id
        assignment.assigned_by = user.id
    else:
        assignment = MentorAssignment(
            application_id=application.id,
            mentor_id=mentor.id,
            assigned_by=user.id
        )
        db.add(assignment)

    if previous_mentor_id != mentor.id:
        create_notification(
            db=db,
            user_id=application.student.user.id,
            title="Mentor Assigned",
            message=f"{mentor.user.full_name} has been assigned as your internship mentor.",
            notification_type="mentor",
            action_url="/student/milestones"
        )

        create_notification(
            db=db,
            user_id=mentor.user.id,
            title="New Student Assigned",
            message=f"You have been assigned to mentor {application.student.user.full_name}.",
            notification_type="mentor",
            action_url="/mentor/students"
        )

    db.commit()

    return RedirectResponse(
        "/company/applications?mentor_updated=1",
        status_code=303
    )
