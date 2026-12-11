import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


class Settings:
    APP_NAME = os.getenv("APP_NAME", "InternBridge")
    APP_ENV = os.getenv("APP_ENV", "development")

    SECRET_KEY = os.getenv("SECRET_KEY")
    DATABASE_URL = os.getenv("DATABASE_URL")

    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL = os.getenv(
        "GROQ_MODEL",
        "openai/gpt-oss-20b"
    )

    UPLOAD_DIR = BASE_DIR / os.getenv(
        "UPLOAD_DIR", "uploads"
    )

    MAX_UPLOAD_SIZE = int(
        os.getenv("MAX_UPLOAD_SIZE", "15728640")
    )

    SESSION_COOKIE_NAME = os.getenv(
        "SESSION_COOKIE_NAME",
        "internbridge_session"
    )

    FIREBASE_API_KEY = os.getenv("FIREBASE_API_KEY", "")
    FIREBASE_AUTH_DOMAIN = os.getenv("FIREBASE_AUTH_DOMAIN", "")
    FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "")
    FIREBASE_STORAGE_BUCKET = os.getenv("FIREBASE_STORAGE_BUCKET", "")
    FIREBASE_MESSAGING_SENDER_ID = os.getenv(
        "FIREBASE_MESSAGING_SENDER_ID", ""
    )
    FIREBASE_APP_ID = os.getenv("FIREBASE_APP_ID", "")

    FIREBASE_SERVICE_ACCOUNT_PATH = os.getenv(
        "FIREBASE_SERVICE_ACCOUNT_PATH",
        ""
    )


settings = Settings()


if not settings.SECRET_KEY:
    raise ValueError("SECRET_KEY is missing from .env")

if not settings.DATABASE_URL:
    raise ValueError("DATABASE_URL is missing from .env")

settings.UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True
)
