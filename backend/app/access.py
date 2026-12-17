import hashlib
from uuid import UUID

from fastapi import Request

from app import usage
from app.database import supabase
from app.errors import PublicError
from app.limits import EXPENSIVE_PATHS


async def protect(request: Request):
    owner = request.scope["owner"]
    path = request.scope["route"].path
    if request.method != "POST" or path not in EXPENSIVE_PATHS:
        yield
        return

    if path == "/process-pdf":
        form = await request.form()
        size = getattr(form.get("file"), "size", 0) or 0
        fingerprint = None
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

    async with usage.reserve(owner, path, request_id, size, fingerprint=fingerprint) as reservation:
        request.scope["usage_headers"] = reservation.headers
        yield
