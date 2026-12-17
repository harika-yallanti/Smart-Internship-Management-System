import secrets

from fastapi.responses import JSONResponse
from firebase_admin import exceptions as firebase_exceptions

from app.config import settings
from app.services.firebase_service import verify_firebase_token
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from app.services.template_service import templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    User,
    StudentProfile,
    CompanyProfile,
    MentorProfile
)
from app.services.auth_service import (
    hash_password,
    verify_password
)


router = APIRouter(tags=["Authentication"])




@router.get("/register")
def register_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={
            "request": request
        }
    )


@router.post("/register")
def register_user(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form(...),
    company_name: str = Form(""),
    db: Session = Depends(get_db)
):
    full_name = full_name.strip()
    email = email.strip().lower()
    role = role.strip().lower()

    if not full_name or len(full_name) > 150:
        return RedirectResponse(
            url="/register?error=invalid_name",
            status_code=303
        )

    if role not in ["student", "company", "mentor"]:
        return RedirectResponse(
            url="/register?error=invalid_role",
            status_code=303
        )

    if len(password) < 8 or len(password.encode("utf-8")) > 72:
        return RedirectResponse(
            url="/register?error=invalid_password",
            status_code=303
        )

    if "@" not in email or len(email) > 255:
        return RedirectResponse(
            url="/register?error=invalid_email",
            status_code=303
        )

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if existing_user:
        return RedirectResponse(
            url="/register?error=email_exists",
            status_code=303
        )

    try:
        user = User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            role=role,
            is_active=True,
            is_verified=False
        )

        db.add(user)
        db.flush()

        if role == "student":
            profile = StudentProfile(
                user_id=user.id
            )

        elif role == "company":
            profile = CompanyProfile(
                user_id=user.id,
                company_name=company_name.strip() or full_name
            )

        else:
            profile = MentorProfile(
                user_id=user.id
            )

        db.add(profile)
        db.commit()

        return RedirectResponse(
            url="/login?registered=1",
            status_code=303
        )

    except IntegrityError:
        db.rollback()

        return RedirectResponse(
            url="/register?error=email_exists",
            status_code=303
        )

    except Exception:
        db.rollback()
        raise


@router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "request": request
        }
    )


@router.post("/login")
def login_user(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    email = email.strip().lower()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user or not verify_password(
        password,
        user.password_hash
    ):
        return RedirectResponse(
            url="/login?error=invalid",
            status_code=303
        )

    if not user.is_active:
        return RedirectResponse(
            url="/login?error=inactive",
            status_code=303
        )

    request.session.clear()
    request.session["user_id"] = user.id
    request.session["user_role"] = user.role
    request.session["_csrf_token"] = secrets.token_urlsafe(32)

    dashboard_url = (
        "/admin" if user.role == "admin"
        else "/mentor/dashboard" if user.role == "mentor"
        else "/dashboard"
    )
    return RedirectResponse(
    url=dashboard_url,
    status_code=303
    )

@router.post("/logout")
def logout_user(request: Request):
    request.session.clear()

    return RedirectResponse(
        url="/login?logout=1",
        status_code=303
    )


@router.get("/firebase-config")
def firebase_config():
    if not all([
        settings.FIREBASE_API_KEY,
        settings.FIREBASE_AUTH_DOMAIN,
        settings.FIREBASE_PROJECT_ID,
        settings.FIREBASE_APP_ID
    ]):
        return JSONResponse(
            status_code=503,
            content={"detail": "Firebase web configuration is incomplete."}
        )

    return {
        "apiKey": settings.FIREBASE_API_KEY,
        "authDomain": settings.FIREBASE_AUTH_DOMAIN,
        "projectId": settings.FIREBASE_PROJECT_ID,
        "storageBucket": settings.FIREBASE_STORAGE_BUCKET,
        "messagingSenderId": settings.FIREBASE_MESSAGING_SENDER_ID,
        "appId": settings.FIREBASE_APP_ID
    }


@router.post("/auth/google")
async def google_auth(
    request: Request,
    db: Session = Depends(get_db)
):
    try:
        data = await request.json()

        id_token = data.get("id_token")
        requested_role = data.get("role", "").strip().lower()
        company_name = data.get("company_name", "").strip()

        if not id_token:
            return JSONResponse(
                status_code=400,
                content={"detail": "Google authentication token is missing."}
            )

        decoded_token = verify_firebase_token(id_token)

        email = decoded_token.get("email", "").strip().lower()
        full_name = decoded_token.get("name", "").strip()
        email_verified = decoded_token.get("email_verified", False)

        if not email or not email_verified:
            return JSONResponse(
                status_code=403,
                content={"detail": "Please use a verified Google email address."}
            )

        if not full_name:
            full_name = email.split("@")[0]

        user = db.query(User).filter(
            User.email == email
        ).first()

        if user:
            if not user.is_active:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Your account is inactive. Please contact support."}
                )

            user.is_verified = True

        else:
            if requested_role not in ["student", "company", "mentor"]:
                return JSONResponse(
                    status_code=400,
                    content={
                        "detail": "Please select an account type on the registration page."
                    }
                )

            user = User(
                full_name=full_name[:150],
                email=email,
                password_hash=hash_password(
                    secrets.token_urlsafe(32)
                ),
                role=requested_role,
                is_active=True,
                is_verified=True
            )

            db.add(user)
            db.flush()

            if requested_role == "student":
                profile = StudentProfile(user_id=user.id)

            elif requested_role == "company":
                profile = CompanyProfile(
                    user_id=user.id,
                    company_name=(company_name or full_name)[:200]
                )

            else:
                profile = MentorProfile(user_id=user.id)

            db.add(profile)

        db.commit()
        db.refresh(user)

        request.session.clear()
        request.session["user_id"] = user.id
        request.session["user_role"] = user.role
        request.session["_csrf_token"] = secrets.token_urlsafe(32)

        dashboard_url = (
            "/admin" if user.role == "admin"
            else "/mentor/dashboard" if user.role == "mentor"
            else "/dashboard"
        )

        return {
            "success": True,
            "redirect_url":  dashboard_url
        }

    except firebase_exceptions.FirebaseError:
        db.rollback()
        return JSONResponse(
            status_code=401,
            content={"detail": "Google authentication failed. Please try again."}
        )

    except (ValueError, TypeError):
        db.rollback()
        return JSONResponse(
            status_code=400,
            content={"detail": "Invalid Google authentication request."}
        )

    except Exception:
        db.rollback()
        raise

