import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest

from app.services import rag_service, vector_store


def collect():
    async def read():
        return [json.loads(event) async for event in rag_service.rag_chat_stream("c", "hi", "s", "r")]

    return asyncio.run(read())


@pytest.fixture
def store(monkeypatch):
    db = Mock()
    db.table.return_value.select.return_value.match.return_value.execute.return_value.data = []
    monkeypatch.setattr(rag_service, "supabase", db)
    monkeypatch.setattr(rag_service, "retrieve_context", AsyncMock(return_value=("context", [{"chunk_index": 1}])))
    monkeypatch.setattr(rag_service, "get_formatted_chat_history", AsyncMock(return_value=""))
    return db.table.return_value


@pytest.mark.parametrize("failure", ["retrieval", "generation", "storage"])
def test_failure_never_confirms_completion(monkeypatch, store, failure):
    async def provider(*args, **kwargs):
        yield "partial"
        if failure == "generation":
            raise RuntimeError("429 RESOURCE_EXHAUSTED")

    monkeypatch.setattr(rag_service, "generate_stream", provider)
    if failure == "retrieval":
        rag_service.retrieve_context.side_effect = RuntimeError("private")
    store.insert.return_value.execute.side_effect = RuntimeError("private")
    events = collect()
    assert [e["type"] for e in events] == (["error"] if failure == "retrieval" else ["chunk", "error"])
    assert events[-1]["code"] == failure
    assert "429" not in events[-1]["message"] and "private" not in events[-1]["message"]
    assert store.insert.called == (failure == "storage")


def test_retry_replays_saved_turn_without_another_write(store):
    store.select.return_value.match.return_value.execute.return_value.data = [
        {"role": "user", "message": "hi"},
        {"role": "assistant", "message": "saved", "sources": []},
    ]
    assert collect() == [
        {"type": "chunk", "content": "saved"},
        {"type": "sources", "sources": []},
        {"type": "done"},
    ]
    store.insert.assert_not_called()


def test_no_matches_are_distinct(store):
    rag_service.retrieve_context.return_value = ("", [])
    store.insert.return_value.execute.return_value.data = [{}, {}]
    assert collect() == [
        {"type": "chunk", "content": "No matching passages found."},
        {"type": "sources", "sources": []},
        {"type": "done"},
    ]


def test_vector_search_distinguishes_outage_from_zero_matches(monkeypatch):
    db = Mock()
    monkeypatch.setattr(vector_store, "supabase", db)
    db.rpc.return_value.execute.return_value.data = []
    assert asyncio.run(vector_store.search_similar_chunks([1], "c")) == []
    db.rpc.return_value.execute.side_effect = RuntimeError("database unavailable")
    with pytest.raises(RuntimeError, match="database unavailable"):
        asyncio.run(vector_store.search_similar_chunks([1], "c"))


@pytest.mark.parametrize("reason", [None, "MAX_TOKENS", "STOP"])
def test_model_must_confirm_normal_completion(monkeypatch, reason):
    from app.services import ai_service

    provider = Mock()
    provider.models.generate_content_stream.return_value = [
        Mock(text="answer", candidates=[Mock(finish_reason=reason)])
    ]
    monkeypatch.setattr(ai_service, "client", provider)

    async def read():
        return [part async for part in ai_service.generate_stream("system", "user")]

    if reason == "STOP":
        assert asyncio.run(read()) == ["answer"]
    else:
        with pytest.raises(RuntimeError, match="incomplete"):
            asyncio.run(read())
