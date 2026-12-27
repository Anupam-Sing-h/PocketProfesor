import asyncio
import json
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import fitz
import httpx
import pytest
from fastapi.testclient import TestClient

from app import usage
from app.access import protect
from app.config import settings
from app.main import app
from app.routers import chat, content, quiz
from app.services import pdf_service, youtube_service
from app.usage import meter_ready
from tests.conftest import FakeSupabase

pytestmark = pytest.mark.usefixtures("offline_routes")

VIDEO_URL = "https://youtu.be/dQw4w9WgXcQ"
CHAT = {"request_id": "11111111-1111-4111-b111-111111111111", "content_id": "synthetic", "message": "A question", "session_id": "session"}
INTERNAL = "synthetic private provider detail"
PDF_HEADERS = {"Idempotency-Key": "11111111-1111-4111-b111-111111111111"}


@pytest.fixture
def pdf_admission(offline_routes, monkeypatch):
    previous = app.dependency_overrides.pop(protect)
    reservation = usage.Reservation(
        owner="offline", path=usage.PDF_PATH, request_id=PDF_HEADERS["Idempotency-Key"],
        pdf_job={"content_id": "fixture", "title": "Processing PDF...", "status": "processing"},
    )
    begin = Mock(return_value=reservation)
    monkeypatch.setattr(usage, "_admit", begin)
    monkeypatch.setattr(usage, "_finish", lambda *_: None)
    try:
        yield begin
    finally:
        app.dependency_overrides[protect] = previous


def transcript_payload(text):
    return {"url": VIDEO_URL, "title": "Synthetic title", "transcript_text": text}


def unexpected_work(*args, **kwargs):
    pytest.fail("Oversized requests must be rejected before database or provider work")


def test_readiness_tracks_database_recovery(client, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, meter_ready, lambda: True)
    available = True
    requests = []

    def database_response(request):
        requests.append(request)
        assert request.url.path == "/rest/v1/rpc/app_ready"
        assert request.method == "POST"
        if not available:
            raise httpx.ConnectError(INTERNAL, request=request)
        return httpx.Response(200, json=True)

    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(database_response), **kwargs),
    )
    assert client.get("/ready").json() == {"status": "ready"}
    available = False
    readiness = client.get("/ready")
    assert readiness.status_code == 503
    assert readiness.json() == {"status": "unavailable"}
    assert client.get("/health").status_code == 200
    available = True
    assert client.get("/ready").status_code == 200
    assert len(requests) == 3


def test_readiness_rejects_missing_configuration_without_query(client, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, meter_ready, lambda: True)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(httpx, "AsyncClient", unexpected_work)
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200


def test_readiness_rejects_success_page_without_database_rows(client, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, meter_ready, lambda: True)
    async def placeholder(*args, **kwargs):
        return httpx.Response(200, text="<html>Paused</html>", request=httpx.Request("GET", "http://test"))

    monkeypatch.setattr(httpx.AsyncClient, "post", placeholder)
    assert client.get("/ready").status_code == 503


def test_unconfigured_meter_refuses_readiness(client, monkeypatch):
    monkeypatch.setattr(httpx, "AsyncClient", unexpected_work)
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200


def test_transcript_limit_precedes_persistence(client, monkeypatch):
    monkeypatch.setattr(content, "supabase", SimpleNamespace(table=unexpected_work))
    response = client.post("/process-video-with-transcript", json=transcript_payload("📚" * 200_001))
    assert response.status_code == 413
    assert response.json()["error_code"] == "transcript_too_large"


def test_chat_limit_precedes_retrieval(client, monkeypatch):
    monkeypatch.setattr(chat, "rag_chat_stream", unexpected_work)
    response = client.post("/chat", json={**CHAT, "message": "📚" * 4_001})
    assert response.status_code == 413
    assert response.json()["error_code"] == "chat_too_long"


def test_pdf_file_limit_precedes_parsing(client, pdf_admission, monkeypatch):
    monkeypatch.setattr(pdf_service, "validate_pdf", unexpected_work)
    response = client.post("/process-pdf", headers=PDF_HEADERS,
                           files={"file": ("book.pdf", b"x" * (20 * 1024**2 + 1))})
    assert response.status_code == 413
    assert response.json()["error_code"] == "pdf_too_large"
    pdf_admission.assert_not_called()


def test_pdf_page_limit_precedes_background_processing(client, pdf_admission, monkeypatch):
    processed = []

    async def process(content_id, _file_bytes, _filename):
        processed.append(content_id)

    monkeypatch.setattr(content, "process_pdf_task", process)
    with fitz.open() as document:
        for _ in range(200):
            document.new_page()
        supported_pdf = document.tobytes()
        document.new_page()
        too_many_pages = document.tobytes()

    accepted = client.post("/process-pdf", headers=PDF_HEADERS, files={"file": ("book.pdf", supported_pdf)})
    rejected = client.post("/process-pdf", headers=PDF_HEADERS, files={"file": ("book.pdf", too_many_pages)})

    assert accepted.status_code == 200
    assert rejected.status_code == 413
    assert rejected.json() == {"detail": "PDF exceeds 200 pages.", "error_code": "pdf_too_large"}
    assert processed == [accepted.json()["content_id"]]
    pdf_admission.assert_called_once()


def test_overlapping_uploads_keep_pdf_validation_and_extraction_on_one_thread(pdf_admission, monkeypatch):
    threads = set()
    results = []

    class Document:
        def __enter__(self):
            threads.add(threading.get_ident())
            time.sleep(0.025)
            return [SimpleNamespace(get_text=lambda _: "Synthetic page")]

        def __exit__(self, *_args):
            pass

    async def extract(_id, data, filename):
        result = await pdf_service.extract_pdf_text(data, filename)
        results.append(result["full_text"])

    monkeypatch.setattr(fitz, "open", lambda **_kwargs: Document())
    monkeypatch.setattr(content, "process_pdf_task", extract)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await asyncio.gather(*(
                client.post("/process-pdf", headers=PDF_HEADERS, files={"file": ("sample.pdf", b"fixture")})
                for _ in range(4)
            ))

    assert [response.status_code for response in asyncio.run(run())] == [200] * 4
    assert results == ["Synthetic page"] * 4
    assert len(threads) == 1


def test_multipart_length_rejected_before_reading_body(client, monkeypatch):
    monkeypatch.setattr(pdf_service, "validate_pdf", unexpected_work)
    response = client.post("/process-pdf", headers={"Content-Length": str(21 * 1024**2)})
    assert response.status_code == 413
    assert response.json()["error_code"] == "request_too_large"


@pytest.mark.parametrize(
    ("path", "headers", "chunks"),
    [
        ("/chat", {"Content-Type": "application/json"}, [b'{"message":"', b"x" * 65_536]),
        (
            "/process-pdf",
            {"Content-Type": "multipart/form-data; boundary=abc"},
            [
                b'--abc\r\nContent-Disposition: form-data; name="file"; filename="book.pdf"\r\n\r\n',
                b"x" * (20 * 1024**2 + 65_536),
            ],
        ),
    ],
)
def test_streaming_body_limit_without_length(path, headers, chunks):
    reached_tail = False

    async def body():
        nonlocal reached_tail
        for chunk in chunks:
            yield chunk
        reached_tail = True

    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.post(path, content=body(), headers=headers)

    response = asyncio.run(request())
    assert response.status_code == 413
    assert response.json()["error_code"] == "request_too_large"
    assert not reached_tail


@pytest.mark.parametrize(
    ("path", "router", "payload"),
    [
        ("/process-video", content, {"url": VIDEO_URL}),
        ("/process-video-with-transcript", content, transcript_payload("Study material")),
        ("/generate-quiz", quiz, {"content_id": "synthetic", "request_id": "11111111-1111-4111-b111-111111111111"}),
    ],
)
def test_unexpected_failure_is_sanitized(monkeypatch, caplog, path, router, payload):
    def fail(_table):
        raise RuntimeError(INTERNAL)

    monkeypatch.setattr(router, "supabase", SimpleNamespace(table=fail))
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(path, json=payload)
    assert response.status_code == 500
    assert response.json() == {"detail": "Something went wrong. Please try again."}
    assert INTERNAL not in caplog.text
    assert "RuntimeError" in caplog.text


def test_validation_does_not_echo_input(client):
    response = client.post("/chat", json={**CHAT, "message": {"private": INTERNAL}})
    assert response.status_code == 422
    assert INTERNAL not in response.text


def test_chat_stream_failure_is_sanitized(monkeypatch, caplog):
    async def fail(*args, **kwargs):
        raise RuntimeError(INTERNAL)
        yield

    monkeypatch.setattr(chat, "rag_chat_stream", fail)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/chat", json=CHAT)
    assert response.status_code == 200
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert [event["type"] for event in events] == ["error"]
    assert INTERNAL not in response.text
    assert INTERNAL not in caplog.text


def test_fetched_transcript_limit_precedes_ai_translation(monkeypatch):
    segments = [SimpleNamespace(text="x" * 200_001, start=0, duration=1)]
    monkeypatch.setattr(youtube_service, "_fetch_transcript_sync", lambda _: (segments, "hi"))
    monkeypatch.setattr("app.services.ai_service.translate_text", unexpected_work)
    monkeypatch.setattr(youtube_service, "translate_text", unexpected_work, raising=False)
    monkeypatch.setattr(httpx, "AsyncClient", unexpected_work)

    async def run():
        with pytest.raises(Exception) as failure:
            await youtube_service.get_transcript(VIDEO_URL)
        assert failure.value.status_code == 413

    asyncio.run(run())


def test_capacity_includes_background_ingestion_and_recovers(monkeypatch):
    async def exercise():
        all_running = asyncio.Event()
        release = asyncio.Event()
        active = 0

        async def blocked_job(*args):
            nonlocal active
            active += 1
            if active == 4:
                all_running.set()
            await release.wait()

        async def generate(*args, **kwargs):
            yield '{"type":"done"}'

        db = FakeSupabase()
        monkeypatch.setattr(content, "supabase", db)
        monkeypatch.setattr(content, "process_transcript_task", blocked_job)
        monkeypatch.setattr(chat, "rag_chat_stream", generate)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            requests = [
                asyncio.create_task(
                    client.post("/process-video-with-transcript", json=transcript_payload("Study material"))
                )
                for _ in range(4)
            ]
            try:
                await asyncio.wait_for(all_running.wait(), timeout=5)
                busy = await client.post("/chat", json=CHAT)
                assert busy.status_code == 503
                assert busy.json()["error_code"] == "capacity_exhausted"
                assert busy.headers["Retry-After"] == "1"
                assert len(db.rows["contents"]) == 4
            finally:
                release.set()
                assert [response.status_code for response in await asyncio.gather(*requests)] == [200] * 4
            assert (await client.post("/chat", json=CHAT)).status_code == 200

    asyncio.run(exercise())
