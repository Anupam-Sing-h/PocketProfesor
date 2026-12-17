import json
from uuid import UUID, uuid4

from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse

from app.database import supabase
from app.errors import CHAT_ERROR, PublicError, log_failure
from app.limits import CHAT_MAX_CHARS
from app.models.schemas import ChatRequest
from app.services.rag_service import rag_chat_stream

router = APIRouter()

@router.post("/chat")
async def chat(request: ChatRequest):
    """RAG chat with streaming Server-Sent Events response."""
    if len(request.message) > CHAT_MAX_CHARS:
        raise PublicError(413, "Chat message exceeds 4,000 characters.", code="chat_too_long")

    try:
        request_id = str(UUID(request.request_id)) if request.request_id is not None else str(uuid4())
    except ValueError:
        raise PublicError(422, "Invalid chat request ID.") from None

    async def events():
        try:
            async for event in rag_chat_stream(
                content_id=request.content_id, message=request.message, session_id=request.session_id,
                request_id=request_id,
            ):
                yield event
        except Exception as exc:
            log_failure("Chat stream", exc)
            yield json.dumps({"type": "error", "message": CHAT_ERROR})

    return EventSourceResponse(events())

@router.get("/chat/history/{content_id}")
async def get_chat_history(content_id: str, session_id: str | None = None):
    query = supabase.table("chat_history") \
        .select("*") \
        .eq("content_id", content_id)

    if session_id:
        query = query.eq("session_id", session_id)

    result = (
        query.order("created_at").order("request_id").order("role", desc=True).order("id").execute()
    )
    return {"messages": result.data}

@router.delete("/chat/history/{content_id}")
async def clear_chat_history(content_id: str):
    supabase.table("chat_history").delete().eq("content_id", content_id).execute()
    return {"status": "cleared"}

