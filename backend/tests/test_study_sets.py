from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.routers import flashcards, quiz
from tests.conftest import FakeSupabase

QUESTION = dict(question="Why?", options=["A", "B", "C", "D"], correct_answer="A", explanation="Because.")
CARD = dict(front="Front", back="Back", difficulty="easy")


@pytest.mark.parametrize("router, field, items", [
    (flashcards, "flashcards", []),
    (flashcards, "flashcards", [CARD, {}]),
    (flashcards, "flashcards", [dict(CARD, front=" ")]),
    (flashcards, "flashcards", [dict(CARD, difficulty="expert")]),
    (flashcards, "flashcards", [CARD, dict(CARD, front=" FRONT ")]),
    (quiz, "questions", [dict(QUESTION, correct_answer="E")]),
    (quiz, "questions", [dict(QUESTION, options=["A", "B", "C", "b "])]),
    (quiz, "questions", [dict(QUESTION, options=["A", "B", "C"])]),
    (quiz, "questions", [dict(QUESTION, explanation=" ")]),
    (quiz, "questions", [QUESTION, dict(QUESTION, question=" why?")]),
])
def test_invalid_set_never_writes(client, monkeypatch, router, field, items):
    db = FakeSupabase({"contents": [{"id": "abc", "raw_text": "sample", "status": "ready"}]})
    db.rpc = Mock()
    monkeypatch.setattr(router, "supabase", db)
    monkeypatch.setattr(router, "generate_structured_json", AsyncMock(return_value={field: items}))
    path = "/generate-quiz" if router == quiz else "/generate-flashcards"
    response = client.post(path, json={"content_id": "abc", "request_id": str(uuid4())})
    assert response.status_code == 502
    assert all(op == "select" for _, op, _ in db.calls)
    db.rpc.assert_not_called()
