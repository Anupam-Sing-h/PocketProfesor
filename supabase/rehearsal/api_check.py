"""Check FastAPI serialization against restored rows without a hosted client."""

import json
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient


class RestoredRows:
    def __init__(self, rows):
        self.rows = rows

    def table(self, name):
        self.row = self.rows[name]
        return self

    def select(self, columns):
        if columns != "*":
            raise ValueError("Unexpected projection")
        return self

    def eq(self, column, value):
        self.data = [self.row] if self.row[column] == value else []
        return self

    def order(self, column):
        self.data.sort(key=lambda row: row[column])
        return self

    def execute(self):
        return SimpleNamespace(data=self.data)


def check_api(content, card, question):
    for row, expected in ((card, 41), (question, 42)):
        key = row["id"]
        if type(key) is not int or abs(key) > 2**53 - 1 or key != expected:
            raise ValueError("Expected a JavaScript-safe integer matching the fixture")

    settings = SimpleNamespace(frontend_url="http://localhost:3000", gemini_api_key="test-dummy-key")
    db = RestoredRows({"contents": content, "flashcards": card, "quizzes": question})
    with patch.dict("sys.modules", {
        "app.config": SimpleNamespace(settings=settings),
        "app.database": SimpleNamespace(supabase=db),
    }):
        from app.main import app
        from app.models.schemas import QuizAnswerRequest

        lesson = content["id"]
        with TestClient(app) as client:
            doc = client.get(f"/contents/{lesson}").raise_for_status().json()
            deck = client.get(f"/flashcards/{lesson}").raise_for_status().json()
            quiz = client.get(f"/quiz/{lesson}").raise_for_status().json()
        if (doc["id"], deck["content_id"], quiz["content_id"]) != (lesson,) * 3:
            raise ValueError("Content ID changed during API reads")
        ids = (deck["flashcards"][0]["id"], quiz["questions"][0]["id"])
        if ids != (41, 42) or any(type(key) is not int for key in ids):
            raise ValueError("Item IDs changed during API reads")
        payload = json.dumps({"content_id": lesson, "answers": {ids[1]: "B"}})
        if QuizAnswerRequest.model_validate_json(payload).answers != {42: "B"}:
            raise ValueError("Quiz answer key did not round-trip")
    print("API reads passed: card=41 question=42")
