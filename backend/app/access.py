import hashlib
import json
from uuid import UUID

from fastapi import Request
from starlette.datastructures import UploadFile

from app import usage
from app.config import settings
from app.database import supabase
from app.errors import PublicError
from app.limits import EXPENSIVE_PATHS, PDF_MAX_BYTES
from app.services import pdf_service


def pdf_fingerprint(file_bytes: bytes, filename: str) -> str:
    digest = hashlib.sha256(file_bytes).hexdigest()
    identity = json.dumps(["pdf-v1", settings.embedding_model, filename, digest])
    return hashlib.sha256(identity.encode()).hexdigest()


async def protect(request: Request):
    owner = request.scope["owner"]
    path = request.scope["route"].path
    if request.method != "POST" or path not in EXPENSIVE_PATHS:
        yield
        return

    if settings.synthetic and path == "/process-video":
        raise PublicError(403, "External videos are disabled in staging.")
    is_pdf = path == usage.PDF_PATH
    if is_pdf:
        form = await request.form()
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise PublicError(422, "A PDF file is required.")
        if (file.size or 0) > PDF_MAX_BYTES:
            raise PublicError(413, f"PDF exceeds {settings.pdf_mib} MiB.", code="pdf_too_large")
        file_bytes = await file.read(PDF_MAX_BYTES + 1)
        size = len(file_bytes)
        if size > PDF_MAX_BYTES:
            raise PublicError(413, f"PDF exceeds {settings.pdf_mib} MiB.", code="pdf_too_large")
        filename = file.filename or ""
        fingerprint = pdf_fingerprint(file_bytes, filename)
        data = {}
    else:
        body = await request.body()
        size = len(body)
        fingerprint = hashlib.sha256(body).hexdigest()
        try:
            data = await request.json() if body else {}
        except ValueError:
            raise PublicError(422, "Expected a JSON object.") from None
        if not isinstance(data, dict):
            raise PublicError(422, "Check the request fields and try again.")

    key = request.headers.get("idempotency-key") if path.startswith("/process-") else data.get("request_id")
    try:
        request_id = str(UUID(str(key)))
    except ValueError:
        raise PublicError(422, "Invalid request ID.") from None
    if path in usage.REPLAY_PATHS:
        try:
            content = str(UUID(str(data.get("content_id"))))
        except ValueError:
            raise PublicError(422, "Invalid content ID.") from None
        rows = supabase.table("contents").select("status").eq("id", content).execute().data
        if not rows:
            raise PublicError(404, "Content not found.")
        if rows[0]["status"] != "ready":
            raise PublicError(400, "Content is still processing.")

    if is_pdf:
        await pdf_service.validate_pdf(file_bytes, filename)
        request.scope["pdf_upload"] = (file_bytes, filename)

    async with usage.reserve(owner, path, request_id, size, fingerprint=fingerprint, pdf_job=is_pdf) as reservation:
        request.scope["usage_headers"] = reservation.headers
        yield
