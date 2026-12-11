
import json
from pathlib import Path

import firebase_admin
from firebase_admin import auth, credentials

from app.config import settings


def get_firebase_app():
    try:
        return firebase_admin.get_app()
    except ValueError:
        pass

    service_account_path = settings.FIREBASE_SERVICE_ACCOUNT_PATH

    if not service_account_path:
        raise RuntimeError(
            "FIREBASE_SERVICE_ACCOUNT_PATH is missing from .env"
        )

    service_account_file = Path(service_account_path)

    if not service_account_file.is_file():
        raise FileNotFoundError(
            "Firebase service-account file was not found."
        )

    with service_account_file.open("r", encoding="utf-8") as file:
        service_account_data = json.load(file)

    service_account_project = service_account_data.get("project_id")

    if not service_account_project:
        raise RuntimeError(
            "Firebase service-account JSON has no project_id."
        )

    configured_project = settings.FIREBASE_PROJECT_ID

    if (
        configured_project
        and configured_project != service_account_project
    ):
        raise RuntimeError(
            "Firebase project ID does not match the service account."
        )

    credential = credentials.Certificate(
        str(service_account_file)
    )

    return firebase_admin.initialize_app(
        credential,
        options={
            "projectId": service_account_project
        }
    )


def verify_firebase_token(id_token: str):
    if not id_token or not id_token.strip():
        raise ValueError("Firebase ID token is required.")

    firebase_app = get_firebase_app()

    return auth.verify_id_token(
        id_token,
        app=firebase_app,
        check_revoked=True
    )
