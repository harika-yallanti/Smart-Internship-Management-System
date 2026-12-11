
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    User,
    StudentProfile,
    CompanyProfile,
    MentorProfile,
    Internship,
    InternshipApplication
)

router = APIRouter(prefix="/admin", tags=["Admin"])

templates = Jinja2Templates(directory="app/templates")


def get_admin_user(request: Request, db: Session):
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

    if user.role != "admin":
        return RedirectResponse("/dashboard", status_code=303)

    return user


@router.get("")
def admin_dashboard(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_admin_user(request, db)

    if isinstance(user, RedirectResponse):
        return user

    statistics = {
        "total_users": db.query(User).count(),
        "active_users": db.query(User).filter(
            User.is_active.is_(True)
        ).count(),
        "students": db.query(StudentProfile).count(),
        "companies": db.query(CompanyProfile).count(),
        "mentors": db.query(MentorProfile).count(),
        "pending_companies": db.query(CompanyProfile).filter(
            CompanyProfile.is_approved.is_(False)
        ).count(),
        "internships": db.query(Internship).count(),
        "applications": db.query(InternshipApplication).count()
    }

    recent_users = db.query(User).order_by(
        User.created_at.desc()
    ).limit(6).all()

    return templates.TemplateResponse(
        request=request,
        name="admin_dashboard.html",
        context={
            "request": request,
            "user": user,
            "statistics": statistics,
            "recent_users": recent_users
        }
    )


@router.get("/users")
def admin_users(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_admin_user(request, db)

    if isinstance(user, RedirectResponse):
        return user

    users = db.query(User).order_by(
        User.created_at.desc()
    ).all()

    return templates.TemplateResponse(
        request=request,
        name="admin_users.html",
        context={
            "request": request,
            "user": user,
            "users": users
        }
    )


@router.post("/users/{user_id}/status")
def update_user_status(
    user_id: int,
    request: Request,
    is_active: bool = Form(...),
    db: Session = Depends(get_db)
):
    admin = get_admin_user(request, db)

    if isinstance(admin, RedirectResponse):
        return admin

    target_user = db.query(User).filter(
        User.id == user_id
    ).first()

    if not target_user:
        return RedirectResponse(
            "/admin/users?error=user_not_found",
            status_code=303
        )

    if target_user.id == admin.id or target_user.role == "admin":
        return RedirectResponse(
            "/admin/users?error=admin_protected",
            status_code=303
        )

    target_user.is_active = is_active
    db.commit()

    return RedirectResponse(
        "/admin/users?updated=1",
        status_code=303
    )

@router.get("/companies")
def admin_companies(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_admin_user(request, db)

    if isinstance(user, RedirectResponse):
        return user

    companies = db.query(CompanyProfile).join(
        User,
        CompanyProfile.user_id == User.id
    ).order_by(
        CompanyProfile.created_at.desc()
    ).all()

    return templates.TemplateResponse(
        request=request,
        name="admin_companies.html",
        context={
            "request": request,
            "user": user,
            "companies": companies
        }
    )

@router.post("/companies/{company_id}/approval")
def update_company_approval(
    company_id: int,
    request: Request,
    is_approved: bool = Form(...),
    db: Session = Depends(get_db)
):
    admin = get_admin_user(request, db)

    if isinstance(admin, RedirectResponse):
        return admin

    company = db.query(CompanyProfile).filter(
        CompanyProfile.id == company_id
    ).first()

    if not company:
        return RedirectResponse(
            "/admin/companies?error=company_not_found",
            status_code=303
        )

    company.is_approved = is_approved
    db.commit()

    return RedirectResponse(
        "/admin/companies?updated=1",
        status_code=303
    )


@router.get("/internships")
def admin_internships(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_admin_user(request, db)

    if isinstance(user, RedirectResponse):
        return user

    internships = db.query(Internship).order_by(
        Internship.created_at.desc()
    ).all()

    return templates.TemplateResponse(
        request=request,
        name="admin_internships.html",
        context={
            "request": request,
            "user": user,
            "internships": internships
        }
    )


@router.post("/internships/{internship_id}/status")
def update_internship_status(
    internship_id: int,
    request: Request,
    status: str = Form(...),
    db: Session = Depends(get_db)
):
    admin = get_admin_user(request, db)

    if isinstance(admin, RedirectResponse):
        return admin

    if status not in ("open", "closed"):
        return RedirectResponse(
            "/admin/internships?error=invalid_status",
            status_code=303
        )

    internship = db.query(Internship).filter(
        Internship.id == internship_id
    ).first()

    if not internship:
        return RedirectResponse(
            "/admin/internships?error=internship_not_found",
            status_code=303
        )

    internship.status = status
    db.commit()

    return RedirectResponse(
        "/admin/internships?updated=1",
        status_code=303
    )


@router.get("/mentors")
def admin_mentors(
    request: Request,
    db: Session = Depends(get_db)
):
    admin = get_admin_user(request, db)

    if isinstance(admin, RedirectResponse):
        return admin

    mentors = db.query(MentorProfile).join(
        User,
        MentorProfile.user_id == User.id
    ).order_by(
        User.full_name.asc()
    ).all()

    companies = db.query(CompanyProfile).filter(
        CompanyProfile.is_approved.is_(True)
    ).order_by(
        CompanyProfile.company_name.asc()
    ).all()

    return templates.TemplateResponse(
        request=request,
        name="admin_mentors.html",
        context={
            "request": request,
            "user": admin,
            "mentors": mentors,
            "companies": companies
        }
    )


@router.post("/mentors/{mentor_id}/company")
def update_mentor_company(
    mentor_id: int,
    request: Request,
    company_id: int = Form(...),
    db: Session = Depends(get_db)
):
    admin = get_admin_user(request, db)

    if isinstance(admin, RedirectResponse):
        return admin

    mentor = db.query(MentorProfile).join(
        User,
        MentorProfile.user_id == User.id
    ).filter(
        MentorProfile.id == mentor_id,
        User.role == "mentor",
        User.is_active.is_(True)
    ).first()

    if not mentor:
        return RedirectResponse(
            "/admin/mentors?error=mentor_not_found",
            status_code=303
        )

    if company_id == 0:
        mentor.company_id = None
    else:
        company = db.query(CompanyProfile).filter(
            CompanyProfile.id == company_id,
            CompanyProfile.is_approved.is_(True)
        ).first()

        if not company:
            return RedirectResponse(
                "/admin/mentors?error=invalid_company",
                status_code=303
            )

        mentor.company_id = company.id

    db.commit()

    return RedirectResponse(
        "/admin/mentors?updated=1",
        status_code=303
    )
