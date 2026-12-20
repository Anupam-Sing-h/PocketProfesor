"""Shared fixtures for offline tests."""

import pytest
from fastapi.testclient import TestClient
from pydantic_settings import DotEnvSettingsSource


def pytest_configure(config):
    # Apply these before test modules import application settings.
    test_env = pytest.MonkeyPatch()
    config.add_cleanup(test_env.undo)
    test_env.setattr(DotEnvSettingsSource, "_read_env_files", lambda self: {})
    test_env.setenv("GEMINI_API_KEY", "test-dummy-key")
    test_env.setenv("GOOGLE_API_KEY", "test-dummy-key")
    test_env.setenv("GOOGLE_GENAI_USE_VERTEXAI", "false")
    test_env.setenv("SUPABASE_URL", "http://database.invalid")
    test_env.setenv("SUPABASE_ANON_KEY", "dummy.jwt.signature")
    test_env.setenv("USAGE_DATABASE_URL", "")
    test_env.delenv("YOUTUBE_COOKIES", raising=False)


class FakeResult:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    """Chainable stand-in for a supabase-py query builder on a single table."""

    def __init__(self, db, table):
        self.db, self.table, self.op, self.payload = db, table, "select", None
        self.filters = {}
        self.one_row = False

    def select(self, *_args, **_kwargs):
        self.op = "select"
        return self

    def insert(self, payload):
        self.op, self.payload = "insert", payload
        return self

    def update(self, payload):
        self.op, self.payload = "update", payload
        return self

    def eq(self, column, value):
        self.filters[column] = value
        return self

    def single(self):
        self.one_row = True
        return self

    def execute(self):
        self.db.calls.append((self.table, self.op, self.payload))
        rows = self.db.rows.setdefault(self.table, [])
        if self.op == "insert":
            row = dict(self.payload)
            rows.append(row)
            return FakeResult([row])

        matched = [
            row for row in rows
            if all(row.get(column) == value for column, value in self.filters.items())
        ]
        if self.op == "update":
            for row in matched:
                row.update(self.payload)
        if self.one_row:
            row, = matched
            return FakeResult(row)
        return FakeResult(matched)


class FakeSupabase:
    def __init__(self, rows=None):
        self.rows = rows or {}
        self.calls = []

    def table(self, name):
        return FakeQuery(self, name)


@pytest.fixture
def client(offline_routes):
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def offline_routes(monkeypatch):
    from contextlib import asynccontextmanager

    from app import database
    from app.access import protect
    from app.main import app

    @asynccontextmanager
    async def sample_account(request):
        yield "offline"

    monkeypatch.setattr(database, "account", sample_account)
    app.dependency_overrides[protect] = lambda: None
    try:
        yield
    finally:
        app.dependency_overrides.pop(protect)
