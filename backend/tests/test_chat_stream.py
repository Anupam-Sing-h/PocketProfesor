"""Chat must report Gemini failures to the client instead of silently dropping the stream."""
import asyncio
import json

from app.services import rag_service


def test_chat_stream_emits_error_event_on_gemini_failure(monkeypatch):
    saved = []

    async def fake_context(*_args, **_kwargs):
        return "context", []

    async def fake_history(*_args, **_kwargs):
        return "No previous conversation."

    async def fake_save(content_id, session_id, role, message, sources=None):
        saved.append(role)

    async def failing_stream(*_args, **_kwargs):
        raise RuntimeError("429 RESOURCE_EXHAUSTED")
        yield  # pragma: no cover - makes this an async generator

    monkeypatch.setattr(rag_service, "retrieve_context", fake_context)
    monkeypatch.setattr(rag_service, "get_formatted_chat_history", fake_history)
    monkeypatch.setattr(rag_service, "save_message", fake_save)
    monkeypatch.setattr(rag_service, "generate_stream", failing_stream)

    async def collect():
        return [json.loads(e) async for e in rag_service.rag_chat_stream("c", "hi", "s")]

    events = asyncio.run(collect())
    assert [e["type"] for e in events] == ["error"]
    assert "429" not in events[0]["message"]  # no raw provider error leaked to users
    assert saved == ["user"]  # the question is kept, but no empty assistant reply
