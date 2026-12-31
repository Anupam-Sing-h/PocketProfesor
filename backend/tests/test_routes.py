"""Phase 1 regression tests: route surface, study progress, error leakage."""
import collections
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.main import app
from app.routers import content, flashcards, study_progress
from tests.conftest import FakeResult, FakeSupabase


def _api_routes():
    return [r for r in app.routes if hasattr(r, "endpoint")]


@pytest.mark.parametrize("path", ["/test-youtube", "/test-process", "/test_chat_insert"])
def test_debug_endpoints_are_gone(client, path):
    assert client.get(path).status_code == 404


def test_no_duplicate_routes():
    keys = [(method, r.path) for r in _api_routes() for method in (r.methods or [])]
    dupes = [k for k, n in collections.Counter(keys).items() if n > 1]
    assert dupes == []


def test_study_progress_served_by_its_own_router():
    owners = {r.endpoint.__module__ for r in _api_routes() if r.path.startswith("/study-progress")}
    assert owners == {"app.routers.study_progress"}


def test_study_progress_defaults_when_no_row(client, monkeypatch):
    monkeypatch.setattr(study_progress, "supabase", FakeSupabase())
    resp = client.get("/study-progress/abc")
    assert resp.status_code == 200
    assert resp.json() == {
        "content_id": "abc", "flashcards_reviewed": 0, "quiz_score": 0, "quiz_attempts": 0,
    }


def test_study_progress_accepts_fractional_quiz_score(client, monkeypatch):
    # quiz_score is a FLOAT column; 3/8 correct is stored as 37.5.
    fake = FakeSupabase({"study_progress": [
        {"content_id": "abc", "flashcards_reviewed": 4, "quiz_score": 37.5, "quiz_attempts": 2},
    ]})
    monkeypatch.setattr(study_progress, "supabase", fake)
    resp = client.get("/study-progress/abc")
    assert resp.status_code == 200
    assert resp.json()["quiz_score"] == 37.5


def test_flashcard_reviewed_increments_existing_row(client, monkeypatch):
    fake = Mock()
    fake.rpc.return_value.execute.return_value = FakeResult(5)
    monkeypatch.setattr(study_progress, "supabase", fake)
    resp = client.post("/study-progress/abc/flashcard-reviewed")
    assert resp.status_code == 200
    assert resp.json()["flashcards_reviewed"] == 5


def test_flashcard_generation_error_does_not_leak_traceback(client, monkeypatch):
    class ExplodingSupabase:
        def table(self, _name):
            raise RuntimeError("secret internal detail at C:\\path\\to\\file.py")

    monkeypatch.setattr(flashcards, "supabase", ExplodingSupabase())
    resp = client.post("/generate-flashcards", json={"content_id": "abc", "request_id": str(uuid4())})
    assert resp.status_code == 500
    body = resp.text
    assert "Traceback" not in body
    assert "secret internal detail" not in body


def test_content_lookup_returns_the_requested_row(client, monkeypatch):
    common = {
        "source_type": "youtube",
        "raw_text": "Synthetic lesson",
        "status": "ready",
        "created_at": "2026-01-01T00:00:00",
    }
    fake = FakeSupabase({"contents": [
        dict(common, id="control", title="Control"),
        dict(common, id="requested", title="Requested"),
    ]})
    monkeypatch.setattr(content, "supabase", fake)

    response = client.get("/contents/requested")

    assert response.status_code == 200
    assert response.json()["id"] == "requested"
    assert response.json()["title"] == "Requested"


def test_content_summaries_select_metadata_and_apply_limit(client, monkeypatch):
    record = {
        "id": "lesson", "title": "Synthetic lesson", "source_type": "pdf",
        "status": "ready", "created_at": "2026-01-01T00:00:00", "raw_text": "Private document text",
    }
    query = Mock()
    query.select.return_value = query
    query.order.return_value = query
    query.limit.return_value = query
    query.execute.return_value = FakeResult([record])
    database = Mock()
    database.table.return_value = query
    monkeypatch.setattr(content, "supabase", database)

    response = client.get("/content-summaries?limit=3")

    assert response.status_code == 200
    assert response.json()["contents"][0]["id"] == "lesson"
    assert "raw_text" not in response.json()["contents"][0]
    query.select.assert_called_once_with("id,title,source_type,status,thumbnail_url,page_count,duration,created_at")
    query.limit.assert_called_once_with(3)


@pytest.mark.parametrize("limit", ["0", "101", "invalid"])
def test_content_summaries_reject_invalid_limits(client, limit):
    assert client.get(f"/content-summaries?limit={limit}").status_code == 422


def test_study_overview_counts_active_sets_without_fetching_bodies(client, monkeypatch):
    metadata = {"id": "lesson", "title": "Lesson", "source_type": "pdf", "status": "ready",
                "created_at": "2026-01-01T00:00:00", "raw_text": "Private document text"}
    records = {
        "contents": Mock(data=[metadata]),
        "study_versions": Mock(data=[{"id": "deck", "kind": "flashcards"}]),
        "flashcards": Mock(count=12),
        "chat_history": Mock(count=2),
        "study_progress": Mock(data=[{"quiz_score": 100, "quiz_attempts": 1, "flashcards_reviewed": 4}]),
    }
    tables = {}
    for name, result in records.items():
        table = tables[name] = Mock()
        table.select.return_value = table
        table.eq.return_value = table
        table.limit.return_value = table
        table.execute.return_value = result
    database = Mock()
    database.table.side_effect = tables.__getitem__
    monkeypatch.setattr(study_progress, "supabase", database)
    response = client.get("/study-overview/lesson")
    assert response.status_code == 200
    result = response.json()
    assert "raw_text" not in result["content"]
    assert (result["flashcard_count"], result["quiz_count"], result["chat_count"]) == (12, 0, 2)
    assert result["progress"]["quiz_attempts"] == 1
    tables["flashcards"].select.assert_called_once_with("id", count="exact")
    tables["flashcards"].eq.assert_any_call("version_id", "deck")
    tables["chat_history"].eq.assert_any_call("role", "user")
    assert "raw_text" not in tables["contents"].select.call_args.args[0]


def test_content_preview_returns_at_most_400_characters(client, monkeypatch):
    fake = FakeSupabase({"contents": [{"id": "lesson", "raw_text": "x" * 405}]})
    monkeypatch.setattr(content, "supabase", fake)
    assert client.get("/contents/lesson/preview").json() == {"text": "x" * 400}
    assert client.get("/contents/missing/preview").status_code == 404


def test_generated_flashcards_return_stored_ids(client, monkeypatch):
    lesson = "Plants use light energy to make sugars."
    front, back = "What powers photosynthesis?", "Light energy."
    generate = AsyncMock(return_value={"flashcards": [{"front": front, "back": back, "difficulty": "medium"}]})
    stored_card = {"id": 41, "stable_card_id": 19, "front": front, "back": back, "difficulty": "medium",
                   "order_index": 0}
    contents = FakeSupabase({"contents": [{"id": "requested", "raw_text": lesson, "status": "ready"}]})
    cards = Mock()
    version = str(uuid4())
    cards.select.return_value.eq.return_value.order.return_value.execute.return_value = FakeResult([stored_card])
    db = Mock()
    db.rpc.return_value.execute.return_value = FakeResult(version)
    db.table.side_effect = lambda name: cards if name == "flashcards" else contents.table(name)
    monkeypatch.setattr(flashcards, "supabase", db)
    monkeypatch.setattr(flashcards, "generate_structured_json", generate)

    response = client.post("/generate-flashcards", json={"content_id": "requested", "request_id": str(uuid4())})

    assert response.status_code == 200
    assert response.json() == {"flashcards": [stored_card], "content_id": "requested", "version_id": version}
    generate.assert_awaited_once()
    assert lesson in generate.await_args.args[1]
    assert db.rpc.call_args.args[1]["p_items"] == [{"front": front, "back": back, "difficulty": "medium"}]
