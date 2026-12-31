import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize("route", [
    "/contents", "/contents/id", "/contents/id/preview", "/contents/id/summary", "/study-overview/id",
    "/content-summaries", "/flashcards/id", "/quiz/id", "/chat/history/id",
    "/study-progress/id",
])
def test_missing_session_cannot_read_private_routes(route):
    with TestClient(app) as api:
        response = api.get(route)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("route", [
    "/generate-quiz", "/generate-flashcards", "/quiz/evaluate", "/chat", "/process-video",
    "/process-video-with-transcript", "/process-pdf", "/study-progress/id/flashcard-reviewed",
])
def test_session_check_precedes_parsing(route):
    kind = "multipart/form-data" if route == "/process-pdf" else "application/json"
    with TestClient(app) as api:
        response = api.post(route, content=b"{", headers={"Content-Type": kind})
        assert response.status_code == 401


def test_invalid_session_and_unavailable_auth_fail_closed(monkeypatch):
    async def reject(*args, **kwargs):
        return httpx.Response(401)

    async def unavailable(*args, **kwargs):
        raise httpx.ConnectError("private")

    with TestClient(app, headers={"Authorization": "Bearer invalid"}) as api:
        monkeypatch.setattr(httpx.AsyncClient, "get", reject)
        assert api.delete("/chat/history/id").status_code == 401
        monkeypatch.setattr(httpx.AsyncClient, "get", unavailable)
        assert api.delete("/contents/id").status_code == 503
        assert api.get("/health").status_code == 200
