from secrets import compare_digest
from threading import BoundedSemaphore

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings
from app.errors import INTERNAL_ERROR, PublicError, log_failure

PDF_MAX_BYTES = settings.pdf_mib * 1024**2
PDF_MAX_PAGES = 200
TRANSCRIPT_MAX_CHARS = 200_000
CHAT_MAX_CHARS = 4_000
STUDY_MATERIAL_PATH = "/generate-study-material"

DEFAULT_BODY_MAX_BYTES = 64 * 1024
BODY_MAX_BYTES = {
    "/process-pdf": PDF_MAX_BYTES + 64 * 1024,
    "/process-video-with-transcript": 2 * 1024**2,
}
EXPENSIVE_PATHS = {
    "/process-pdf",
    "/process-video",
    "/process-video-with-transcript",
    "/generate-flashcards",
    "/generate-quiz",
    STUDY_MATERIAL_PATH,
    "/chat",
}


def check_transcript_size(character_count: int) -> None:
    if character_count > TRANSCRIPT_MAX_CHARS:
        raise PublicError(413, "Transcript exceeds 200,000 characters.", code="transcript_too_large")


class StagingBoundary:
    """Authenticate the server hop before CORS, routing, sessions or body reads."""

    def __init__(self, app: ASGIApp):
        self.app = app
        self.expected = settings.staging_proxy_secret.get_secret_value().encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            supplied = [value for key, value in scope["headers"] if key.lower() == b"x-study-proxy"]
            if len(supplied) != 1 or not self.expected or not compare_digest(supplied[0], self.expected):
                await JSONResponse({"detail": "Forbidden"}, status_code=403,
                                   headers={"Cache-Control": "no-store"})(scope, receive, send)
                return
        await self.app(scope, receive, send)


class RequestBoundary:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.capacity = BoundedSemaphore(4)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        is_write = scope["method"] in {"POST", "PUT", "PATCH", "DELETE"}
        limit = BODY_MAX_BYTES.get(path, DEFAULT_BODY_MAX_BYTES)
        received = 0
        started = False
        acquired = False

        def body_too_large() -> PublicError:
            return PublicError(413, "Request body exceeds the size limit.", code="request_too_large")

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise body_too_large()
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "private, no-store"
                headers.update(scope.get("usage_headers", {}))
            await send(message)

        try:
            if is_write:
                length = dict(scope["headers"]).get(b"content-length")
                if length is not None:
                    if not length.isdigit() or len(length) > 20:
                        raise PublicError(400, "Invalid Content-Length header.")
                    if int(length) > limit:
                        raise body_too_large()
            if scope["method"] == "POST" and path in EXPENSIVE_PATHS:
                acquired = self.capacity.acquire(blocking=False)
                if not acquired:
                    raise PublicError(
                        503,
                        "The study service is busy. Please try again shortly.",
                        code="capacity_exhausted",
                        headers={"Retry-After": "1"},
                    )
            await self.app(scope, limited_receive if is_write else receive, tracked_send)
        except PublicError as exc:
            if not started:
                await exc.response()(scope, receive, send)
        except Exception as exc:
            log_failure("API request", exc)
            if not started:
                await JSONResponse({"detail": INTERNAL_ERROR}, status_code=500)(scope, receive, send)
        finally:
            if acquired:
                self.capacity.release()
