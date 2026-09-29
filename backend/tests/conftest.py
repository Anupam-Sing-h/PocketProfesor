"""Shared test fixtures.

Dummy credentials are forced *before* the app is imported so tests never touch
the real Supabase project or Gemini key from backend/.env (real env vars take
priority over the .env file in pydantic-settings).
"""
import os

os.environ["GEMINI_API_KEY"] = "test-dummy-key"
os.environ["SUPABASE_URL"] = "http://127.0.0.1:54321"
os.environ["SUPABASE_SERVICE_KEY"] = "dummy.jwt.signature"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


class FakeResult:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    """Chainable stand-in for a supabase-py query builder on a single table."""

    def __init__(self, db, table):
        self.db, self.table, self.op, self.payload = db, table, "select", None

    def select(self, *_args, **_kwargs):
        self.op = "select"
        return self

    def insert(self, payload):
        self.op, self.payload = "insert", payload
        return self

    def update(self, payload):
        self.op, self.payload = "update", payload
        return self

    def eq(self, *_args):
        return self

    def execute(self):
        self.db.calls.append((self.table, self.op, self.payload))
        rows = self.db.rows.setdefault(self.table, [])
        if self.op == "insert":
            rows.append(dict(self.payload))
        elif self.op == "update":
            for row in rows:
                row.update(self.payload)
        return FakeResult(list(rows))


class FakeSupabase:
    def __init__(self, rows=None):
        self.rows = rows or {}
        self.calls = []

    def table(self, name):
        return FakeQuery(self, name)


@pytest.fixture
def client():
    return TestClient(app)
