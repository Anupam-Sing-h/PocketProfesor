"""Phase 1 regression tests: route surface, study progress, error leakage."""
import collections

import pytest

from app.main import app
from app.routers import flashcards, study_progress
from tests.conftest import FakeSupabase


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
    fake = FakeSupabase({"study_progress": [
        {"content_id": "abc", "flashcards_reviewed": 4, "quiz_score": 0, "quiz_attempts": 0},
    ]})
    monkeypatch.setattr(study_progress, "supabase", fake)
    resp = client.post("/study-progress/abc/flashcard-reviewed")
    assert resp.status_code == 200
    assert resp.json()["flashcards_reviewed"] == 5


def test_flashcard_generation_error_does_not_leak_traceback(client, monkeypatch):
    class ExplodingSupabase:
        def table(self, _name):
            raise RuntimeError("secret internal detail at C:\\path\\to\\file.py")

    monkeypatch.setattr(flashcards, "supabase", ExplodingSupabase())
    resp = client.post("/generate-flashcards", json={"content_id": "abc"})
    assert resp.status_code == 500
    body = resp.text
    assert "Traceback" not in body
    assert "secret internal detail" not in body
