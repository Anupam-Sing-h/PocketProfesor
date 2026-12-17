"""Synthetic FastAPI regressions against the restored, socket-only study database."""

import asyncio
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from api_check import LESSON
from app.main import app
from app.routers import flashcards, quiz
from app.services import rag_service as rag
from fastapi.testclient import TestClient


def sql(statement):
    return subprocess.check_output(
        [
            "psql",
            "-XAtq",
            "-v",
            "ON_ERROR_STOP=1",
            "pp0_dst_0840a609",
            "-c",
            statement,
        ],
        text=True,
    ).strip()


def request():
    return {"content_id": LESSON, "request_id": str(uuid4())}


def install_stubs():
    async def embed(query):
        return [1.0] + [0.0] * 767

    async def stream(system, user, **kwargs):
        yield "Synthetic reply"
        if "interrupt-me" in user:
            raise RuntimeError("Injected interruption")

    async def generate(system, user, **kwargs):
        return {
            "questions": [
                {
                    "question": f"Axis {i}?",
                    "options": ["X", "Y", "Both", "Neither"],
                    "correct_answer": "Y",
                    "explanation": "Y is vertical.",
                }
                for i in range(8)
            ],
            "flashcards": [{"front": f"Card {i}", "back": "Y", "difficulty": "easy"} for i in range(2)],
        }

    rag.generate_query_embedding = embed
    rag.generate_stream = stream
    quiz.generate_structured_json = flashcards.generate_structured_json = generate


def check_sets(client, observe):
    for router, kind, field, table, key in [
        (flashcards, "flashcards", "flashcards", "flashcards", "front"),
        (quiz, "quiz", "questions", "quizzes", "question"),
    ]:
        check_set(client, observe, router, kind, field, table, key)


def check_set(client, observe, router, kind, field, table, key):
    endpoint = f"/generate-{kind}"
    path = f"/{kind}/{LESSON}"
    generate = router.generate_structured_json
    items = asyncio.run(generate("", ""))[field]
    original = client.get(path).raise_for_status().json()[field]
    invalid = {} if kind == "flashcards" else dict(items[0], correct_answer="Missing")

    async def malformed(*args, **kwargs):
        return {field: [items[1], invalid]}

    router.generate_structured_json = malformed
    response = client.post(endpoint, json=request())
    observe(
        f"{kind} invalid output",
        response.status_code >= 400 and client.get(path).json().get(field) == original,
    )
    router.generate_structured_json = generate
    if client.get(path).json().get(field) != original:
        client.post(endpoint, json=request())
    previous = client.get(path).json()[field]
    sql(f"ALTER TABLE {table} ADD CONSTRAINT injected CHECK (order_index <> 1) NOT VALID")
    try:
        response = client.post(endpoint, json=request())
        observe(
            f"{kind} insert rollback",
            response.status_code >= 400 and client.get(path).json().get(field) == previous,
        )
    finally:
        sql(f"ALTER TABLE {table} DROP CONSTRAINT injected")

    barrier = Barrier(2, timeout=10)

    def race():
        with TestClient(app, raise_server_exceptions=False) as peer:
            barrier.wait()
            return peer.post(endpoint, json=request())

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(race) for _ in range(2)]
        responses = [future.result() for future in futures]
    active = client.get(path).json()[field]
    observe(
        f"{kind} simultaneous activation",
        len(active) == len(items)
        and all(r.status_code in (200, 409) for r in responses)
        and any(active == r.json().get(field) for r in responses)
        and len({item[key] for item in active}) == len(items),
    )
    body = request()
    first = client.post(endpoint, json=body).raise_for_status().json()
    second = client.post(endpoint, json=body).raise_for_status().json()
    current = client.get(path).json()
    observe(
        f"{kind} retry",
        first[field] == second[field] == current[field]
        and first.get("version_id") is not None
        and first["version_id"] == current["version_id"],
    )
    newer = client.post(endpoint, json=request()).raise_for_status().json()
    replay = client.post(endpoint, json=body).raise_for_status().json()
    observe(
        f"{kind} superseded retry",
        replay == newer == client.get(path).json() and newer[field] != first[field],
    )


def check_history(client, observe):
    sql(f"""INSERT INTO chat_history(content_id, session_id, role, message, created_at)
        SELECT '{LESSON}', 'history', 'user', 'turn-' || i, now() - (13-i) * interval '1 second'
        FROM generate_series(1,12) i""")
    history = asyncio.run(rag.get_formatted_chat_history(LESSON, "history"))
    observe(
        "context 3 through 12",
        [line.split("turn-")[-1] for line in history.splitlines()] == [str(i) for i in range(3, 13)],
    )

    def chat(message):
        return client.post("/chat", json=dict(request(), session_id="faults", message=message)).text

    sql("REVOKE EXECUTE ON FUNCTION match_chunks FROM public, service_role")
    try:
        failed = chat("unavailable")
        observe("retrieval failure", "retrieval" in failed and '"done"' not in failed)
    finally:
        sql("GRANT EXECUTE ON FUNCTION match_chunks TO public, service_role")
    failed = chat("interrupt-me")
    observe("interruption", "generation" in failed and '"done"' not in failed)
    sql("ALTER TABLE chat_history ADD CONSTRAINT injected CHECK (role <> 'assistant') NOT VALID")
    try:
        failed = chat("cannot save")
        observe(
            "failed storage",
            "storage" in failed
            and '"done"' not in failed
            and sql("SELECT count(*) FROM chat_history WHERE session_id='faults'") == "0",
        )
    finally:
        sql("ALTER TABLE chat_history DROP CONSTRAINT injected")
    empty_id = sql(
        "INSERT INTO contents(title, source_type, raw_text, status) "
        "VALUES ('Empty', 'pdf', 'Empty', 'ready') RETURNING id"
    )
    empty = client.post(
        "/chat", json=dict(request(), content_id=empty_id, session_id="empty", message="anything")
    ).text
    observe("zero matches", "No matching passages" in empty or "no_match" in empty)


def run(client, observe):
    install_stubs()
    original = client.get(f"/quiz/{LESSON}").raise_for_status().json()
    observe("hidden key", not {"correct_answer", "explanation"} & original["questions"][0].keys())
    body = dict(request(), answers={"42": "B. Y"}, version_id=original.get("version_id"))
    result = client.post("/quiz/evaluate", json=body).raise_for_status().json()
    observe("stored question 42", result["score"] == 1 and result["results"][0]["question_id"] == 42)
    refreshed = client.get(f"/quiz/{LESSON}").raise_for_status().json()
    observe(
        "only grade summary on reload",
        refreshed.get("latest_result") == {"score": 1, "total": 1, "percentage": 100}
        and "correct_answer" not in json.dumps(refreshed)
        and "explanation" not in json.dumps(refreshed),
    )
    check_sets(client, observe)
    replay = client.post("/quiz/evaluate", json=body).json()
    observe("historical result", replay == result and result["score"] == 1)
    check_history(client, observe)
    if original.get("version_id"):
        persisted = sql("""SELECT result FROM quiz_attempts a JOIN quizzes q ON a.version_id=q.version_id
                            WHERE q.id=42 ORDER BY a.id DESC LIMIT 1""")
        observe("SQL historical attempt", json.loads(persisted) == result)
        for kind in ("quiz", "flashcards"):
            count = sql(
                f"SELECT count(*) FROM study_versions WHERE active AND kind='{kind}' AND content_id='{LESSON}'"
            )
            observe(f"SQL active {kind}", count == "1")
