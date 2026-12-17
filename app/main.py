from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.services.csrf_service import CSRFMiddleware
from app.routers import auth, dashboard, admin, company, student, mentor, chat, notifications

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Powered Smart Internship Management Platform",
    version="1.0.0"
)

app.add_middleware(CSRFMiddleware)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    session_cookie=settings.SESSION_COOKIE_NAME,
    max_age=60 * 60 * 8,
    same_site="lax",
    https_only=settings.APP_ENV == "production"
)

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static"
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(admin.router)
app.include_router(company.router)
app.include_router(student.router)
app.include_router(mentor.router)
app.include_router(chat.router)
app.include_router(notifications.router)

@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(
        url="/login",
        status_code=303
    )

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": settings.APP_NAME
    }
