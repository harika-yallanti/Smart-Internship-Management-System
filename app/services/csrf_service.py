import secrets
from tempfile import SpooledTemporaryFile

from starlette.requests import Request
from starlette.responses import Response


class CSRFMiddleware:
    SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}
    FORM_CONTENT_TYPES = {
        "application/x-www-form-urlencoded",
        "multipart/form-data"
    }

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope["method"].upper()
        session = scope.get("session")

        if method in self.SAFE_METHODS:
            path = scope.get("path", "")

            if (
                session is not None
                and not path.startswith("/static/")
                and not session.get("_csrf_token")
            ):
                session["_csrf_token"] = secrets.token_urlsafe(32)

            await self.app(scope, receive, send)
            return

        expected_token = (
            session.get("_csrf_token")
            if session is not None
            else None
        )

        if not expected_token:
            await self.reject(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        submitted_token = headers.get(b"x-csrf-token", b"").decode(
            "utf-8",
            errors="ignore"
        )

        body_file = None

        if not submitted_token:
            content_type = headers.get(b"content-type", b"").decode(
                "latin-1"
            ).split(";", 1)[0].strip().lower()

            if content_type in self.FORM_CONTENT_TYPES:
                body_file = SpooledTemporaryFile(max_size=1024 * 1024)

                try:
                    body_size = 0

                    while True:
                        message = await receive()

                        if message["type"] == "http.disconnect":
                            body_file.close()
                            await self.reject(scope, receive, send)
                            return

                        if message["type"] != "http.request":
                            continue

                        chunk = message.get("body", b"")
                        body_file.write(chunk)
                        body_size += len(chunk)

                        if not message.get("more_body", False):
                            break

                    body_file.seek(0)

                    async def replay_receive():
                        chunk = body_file.read(64 * 1024)

                        if body_file.tell() <= body_size and chunk:
                            return {
                                "type": "http.request",
                                "body": chunk,
                                "more_body": body_file.tell() < body_size
                            }

                        return await receive()

                    request = Request(
                        scope,
                        receive=replay_receive
                    )

                    form = await request.form()

                    try:
                        submitted_token = form.get("csrf_token", "")
                    finally:
                        await form.close()

                    body_file.seek(0)

                except Exception:
                    body_file.close()
                    await self.reject(
                        scope,
                        receive,
                        send,
                        status_code=400,
                        detail="Invalid form submission."
                    )
                    return

        valid = (
            isinstance(submitted_token, str)
            and secrets.compare_digest(
                expected_token,
                submitted_token
            )
        )

        if not valid:
            if body_file is not None:
                body_file.close()

            await self.reject(scope, receive, send)
            return

        try:
            if body_file is not None:
                async def replay_request_body():
                    chunk = body_file.read(64 * 1024)

                    if chunk:
                        return {
                            "type": "http.request",
                            "body": chunk,
                            "more_body": body_file.tell() < body_size
                        }

                    return await receive()

                await self.app(scope, replay_request_body, send)
            else:
                await self.app(scope, receive, send)
        finally:
            if body_file is not None:
                body_file.close()

    async def reject(
        self,
        scope,
        receive,
        send,
        status_code=403,
        detail="CSRF validation failed."
    ):
        response = Response(
            detail,
            status_code=status_code,
            media_type="text/plain"
        )

        await response(scope, receive, send)
