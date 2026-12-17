import logging
from http import HTTPStatus

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)
INTERNAL_ERROR = "Something went wrong. Please try again."
CHAT_ERROR = "The chat service is unavailable right now. Please try again later."


class PublicError(HTTPException):
    """An HTTP error with application-authored text safe to send to the client."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        *,
        code: str | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(status_code, detail, headers)
        self.code = code

    def response(self) -> JSONResponse:
        content = {"detail": self.detail}
        if self.code:
            content["error_code"] = self.code
        return JSONResponse(content, status_code=self.status_code, headers=self.headers)


def log_failure(operation: str, exc: Exception) -> None:
    logger.error("%s failed (%s)", operation, type(exc).__name__)


async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    if isinstance(exc, PublicError):
        return exc.response()
    if exc.status_code >= 500:
        log_failure("HTTP request", exc)
        return JSONResponse({"detail": INTERNAL_ERROR}, status_code=exc.status_code)
    return JSONResponse(
        {"detail": HTTPStatus(exc.status_code).phrase},
        status_code=exc.status_code,
        headers=exc.headers,
    )


async def handle_validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": "Check the request fields and try again."}, status_code=422)
