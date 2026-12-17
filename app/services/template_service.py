from pathlib import Path

from starlette.requests import Request
from starlette.templating import Jinja2Templates

from app.services.time_service import format_india_time


BASE_DIR = Path(__file__).resolve().parent.parent


def csrf_context(request: Request):
    return {
        "csrf_token": request.session.get("_csrf_token", "")
    }


templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates"),
    context_processors=[csrf_context]
)

templates.env.filters["india_time"] = format_india_time
