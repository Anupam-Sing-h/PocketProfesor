"""Exercise the synthetic profile with loopback Auth and real PostgREST."""

import os
import secrets
import subprocess
import sys
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

from accounts import CONTROL, LESSON, Gateway, headers, sql
from api_check import LOOPBACK, RestProxyServer
from fastapi.testclient import TestClient


def query(statement):
    return subprocess.check_output([*sql, statement]).decode().strip()


def check():
    from app.main import app
    from app.services import youtube_service

    proxy = {"X-Study-Proxy": os.environ["STAGING_PROXY_SECRET"]}
    user = headers(LESSON)
    a, b = {**proxy, **user}, {**proxy, **headers(CONTROL)}
    query(f"""
        INSERT INTO auth.users(id) VALUES ('{LESSON}'), ('{CONTROL}');
        INSERT INTO contents(owner_id,id,title,source_type,raw_text,status)
        VALUES ('{LESSON}','{LESSON}','Axes','pdf','The horizontal axis increases toward the right and decreases toward the left. The vertical axis increases upward and decreases downward. Coordinates give the horizontal position first and the vertical position second.','ready');
    """)
    with TestClient(app, raise_server_exceptions=False) as client:
        path = f"/contents/{LESSON}"
        direct = client.get(path, headers=user).status_code
        own = client.get(path, headers=a).status_code
        other = client.get(path, headers=b).status_code
        anonymous = client.get(path, headers=proxy).status_code
        ready = client.get("/ready", headers=proxy).status_code
        with patch.object(youtube_service, "get_transcript", side_effect=RuntimeError("blocked")) as video:
            result = client.post("/process-video", headers={**a, "Idempotency-Key": str(uuid4())},
                                 json={"url": "https://youtu.be/abcdefghijk"})
        rows = int(query("SELECT count(*) FROM contents"))
        print(f"Direct bearer {direct}, proxy owner {own}, other {other}, missing session {anonymous}, readiness {ready}")
        print(f"Video HTTP {result.status_code}, retrieval attempts {video.call_count}, SQL lessons {rows}")
        if (direct, own, other, anonymous, ready, result.status_code, video.call_count, rows) != (
            403, 200, 404, 401, 200, 403, 0, 1
        ):
            raise AssertionError("NOT VERIFIED")
        print("Staging boundary verified")
        exercise(client, a, b, proxy)


def exercise(client, a, b, proxy):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    import fitz
    from app.config import settings
    from app.main import app
    from app.services.synthetic import synthetic_client
    from pydantic import SecretStr

    models = synthetic_client.models
    assert not settings.gemini_api_key
    assert client.get("/ready").status_code == 403
    assert client.get("/contents", headers={**a, "X-Study-Proxy": "invalid"}).status_code == 403
    assert client.get("/contents", headers=[*a.items(), *proxy.items()]).status_code == 403
    for key, value in (("usage_database_url", SecretStr("")), ("supabase_anon_key", "")):
        with patch.object(settings, key, value):
            assert client.get("/ready", headers=proxy).status_code == 503
    print("Wrong and duplicate proxy credentials denied. Readiness needs both stores.")

    def job(content=LESSON):
        return {"content_id": content, "request_id": str(uuid4())}

    limit = 4 * 1024**2
    with fitz.open() as doc:
        doc.new_page().insert_text((55, 55), "Synthetic horizontal axis")
        data = doc.tobytes().ljust(limit, b" ")
    upload = {**a, "Idempotency-Key": str(uuid4())}

    def pdf(body):
        return client.post("/process-pdf", headers=upload, files={"file": ("axes.pdf", body, "application/pdf")})

    assert pdf(data + b" ").status_code == 413
    assert query("SELECT count(*) FROM study_usage.work") == "0"
    saved = pdf(data).raise_for_status().json()["content_id"]
    assert client.get(f"/contents/{saved}", headers=a).json()["status"] == "ready"
    assert client.get(f"/contents/{saved}", headers=b).status_code == 404
    assert query("SELECT upload_bytes FROM study_usage.daily_usage WHERE owner=''") == str(limit)
    print("4 MiB PDF ready, one extra byte rejected before charging, SQL upload bytes 4194304")

    quiz = "/generate-quiz"
    first = job()
    assert client.post(quiz, headers=b, json=first).status_code == 404
    entered, resume = Event(), Event()
    generate = models.generate_content

    def held(**kwargs):
        entered.set()
        assert resume.wait(12)
        return generate(**kwargs)

    def submit():
        with TestClient(app) as peer:
            return peer.post(quiz, headers=a, json=first)

    with patch.object(models, "generate_content", held), ThreadPoolExecutor(1) as pool:
        pending = pool.submit(submit)
        try:
            assert entered.wait(12)
            assert client.post(quiz, headers=a, json=first).status_code == 409
            assert client.post(quiz, headers=a, json=job()).status_code == 429
        finally:
            resume.set()
        result = pending.result().raise_for_status().json()
    assert len(result["questions"]) == 8
    assert client.post(quiz, headers=a, json=first).json() == result
    deck = client.post("/generate-flashcards", headers=a, json=job()).raise_for_status().json()
    assert len(deck["flashcards"]) == 12
    turn = dict(job(saved), message="Horizontal?", session_id="sample")
    for _ in range(2):
        stream = client.post("/chat", headers=a, json=turn).text
        assert '"done"' in stream and "Synthetic" in stream
    assert query("SELECT count(*) FROM chat_history") == "2"
    assert models.counts() == {"embedding": 2, "quiz": 1, "flashcards": 1, "chat": 1}
    assert query("SELECT requests,tokens FROM study_usage.daily_usage WHERE owner=''") == "5|52"
    print("Eight questions, twelve cards, duplicate 409, concurrent 429, quiz and chat replay. SQL 5 calls, 52 tokens.")

    retry = job()
    with patch.object(models, "generate_content", side_effect=RuntimeError("fixture")):
        assert client.post(quiz, headers=a, json=retry).status_code == 500
    assert client.post(quiz, headers=a, json=retry).status_code == 200
    with patch.dict(os.environ, USAGE_GLOBAL_DAILY_REQUESTS="7"):
        assert client.post(quiz, headers=a, json=job()).status_code == 429
        assert client.post(quiz, headers=a, json=retry).status_code == 200
    assert query("SELECT requests FROM study_usage.daily_usage WHERE owner=''") == "7"
    assert models.counts()["quiz"] == 2
    print("Failed attempt charged, same ID recovered once, daily cap enforced, replay free")


external_attempts = []


def audit_network(event, args):
    if event == "socket.getaddrinfo":
        host = args[0]
    elif event == "socket.connect" and isinstance(args[1], tuple):
        host = args[1][0]
    else:
        return
    if host not in (LOOPBACK, b"127.0.0.1", "::1"):
        external_attempts.append(event)
        raise AssertionError("Unexpected network destination")


sys.addaudithook(audit_network)
with RestProxyServer((LOOPBACK, 55431), Gateway) as server:
    os.environ.update(APP_MODE="synthetic-staging", SUPABASE_URL="http://127.0.0.1:55431",
                      SUPABASE_ANON_KEY="synthetic", FRONTEND_URL="http://127.0.0.1:3001",
                      STAGING_PROXY_SECRET=secrets.token_hex(32))
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        check()
        assert not external_attempts
        print("No external DNS or socket attempts observed by the Python audit hook")
    finally:
        server.shutdown()
        thread.join()
