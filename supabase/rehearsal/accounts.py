import json
import logging
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Thread
from types import SimpleNamespace as Record
from unittest.mock import patch
from uuid import uuid4

import httpx
import jwt
import psycopg
from api_check import CONTROL, LESSON, LOOPBACK, RestProxy, RestProxyServer
from fastapi.testclient import TestClient
from isolation import isolation
from pydantic import SecretStr

secret = os.environ.pop("PGRST_JWT_SECRET")
sql = ["psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-c"]
logging.disable(logging.CRITICAL)


def headers(user, seconds=300, guest=False):
    claims = {"sub": user, "role": "authenticated", "exp": int(time.time()) + seconds, "is_anonymous": guest}
    return {"Authorization": "Bearer " + jwt.encode(claims, secret, algorithm="HS256")}


class Gateway(RestProxy):
    routes = {
        "GET": RestProxy.routes["GET"] | {"/chunks", "/ingestion_jobs", "/flashcard_reviews"},
        "POST": RestProxy.routes["POST"] | {"/rpc/app_ready", "/rpc/start_pdf_ingestion", "/rpc/publish_pdf_ingestion",
                                           "/rpc/flashcard_review_queue", "/rpc/record_flashcard_review",
                                           "/rpc/add_quiz_review_card", "/rpc/export_flashcard_review_history",
                                           "/contents", "/chunks"},
        "DELETE": {"/chat_history", "/contents"},
        "PATCH": {"/contents"},
    }

    def do_GET(self):
        if self.path != "/auth/v1/user":
            return self.forward()
        try:
            claims = jwt.decode(self.headers.get("Authorization", "")[7:], secret, algorithms=["HS256"])
        except jwt.InvalidTokenError:
            return self.send_error(401)
        body = json.dumps(dict(claims, id=claims["sub"])).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_DELETE = do_PATCH = RestProxy.forward


vector = [1.0] + [0.0] * 767
calls = []
ready = Event()
release = Event()


class Provider:
    fail = False

    def generate_content(self, **kwargs):
        if self.fail:
            calls.append("failed generation")
            raise RuntimeError("injected generation failure")
        calls.append("generate")
        if len(calls) == 2:
            ready.set()
        assert release.wait(15)
        question = {"question": "Vertical?", "options": ["A", "B", "C", "D"],
                    "correct_answer": "B", "explanation": "Second"}
        return Record(text=json.dumps({"questions": [question]}), usage_metadata=Record(total_token_count=17))

    def embed_content(self, **kwargs):
        calls.append("embed")
        return Record(embeddings=[Record(values=vector, statistics=Record(token_count=4))])

    def generate_content_stream(self, **kwargs):
        calls.append("stream")
        if self.fail:
            raise RuntimeError("injected stream failure")
        yield Record(text="Synthetic reply", candidates=[Record(finish_reason="STOP")],
                     usage_metadata=Record(total_token_count=10))


def run():
    from app.config import settings
    from app.main import app
    from app.services import ai_service, embedding_service

    ai_service.client = embedding_service.client = Record(models=Provider())
    a, b = headers(LESSON), headers(CONTROL)
    api = "http://127.0.0.1:3000"
    with TestClient(app, raise_server_exceptions=False) as client, httpx.Client(base_url=api) as rest:
        assert client.get("/ready").status_code == 200
        publisher = "study_usage.publish_study_material(uuid,uuid,text,uuid,text,jsonb,uuid[])"
        subprocess.run([*sql, f"REVOKE EXECUTE ON FUNCTION {publisher} FROM study_meter"], check=True)
        try:
            assert client.get("/ready").status_code == 503
        finally:
            subprocess.run([*sql, f"GRANT EXECUTE ON FUNCTION {publisher} TO study_meter"], check=True)
        assert client.get("/ready").status_code == 200
        for bad in ({}, headers(LESSON, -10), headers(LESSON, guest=True), {"Authorization": "Bearer invalid"}):
            assert client.get("/contents", headers=bad).status_code == 401
        assert rest.get("/contents").status_code in (401, 403)
        for user, auth in [(LESSON, a), (CONTROL, b)]:
            subprocess.run([*sql, f"INSERT INTO auth.users(id) VALUES ('{user}')"], check=True)
            assert client.get("/contents", headers=auth).json() == {"contents": []}
            rest.post("/contents", headers=auth, json=dict(id=user, title="Axes", source_type="pdf",
                      raw_text="X and Y", status="ready")).raise_for_status()
            rest.post("/chunks", headers=auth, json=dict(content_id=user, chunk_text="X", chunk_index=0,
                      embedding=vector, metadata={"source_page": 1})).raise_for_status()
            rest.post("/chat_history", headers=auth, json=dict(content_id=user, session_id="sample",
                      role="user", message="Which axis?")).raise_for_status()
        assert isolation(client, LESSON, a, b, sql)
        passage = f"/contents/{LESSON}/passages/0"
        assert client.get(passage, headers=a).json() == {"text": "X", "page": 1}
        assert client.get(passage, headers=b).status_code == 404
        assert client.get(passage).status_code == 401
        assert client.get(f"/contents/{LESSON}/passages/99", headers=a).status_code == 404
        assert rest.get("/contents", headers=headers(LESSON, guest=True)).json() == []
        assert rest.post("/contents", headers=b, json=dict(owner_id=LESSON, title="Foreign",
                         source_type="pdf", raw_text="")).status_code == 403
        assert rest.post("/chunks", headers=b, json=dict(content_id=LESSON, chunk_text="Foreign",
                         chunk_index=1)).status_code == 409
        assert rest.get("/quizzes?select=correct_answer", headers=a).status_code == 403
        assert client.delete(f"/contents/{LESSON}", headers=b).is_success
        assert client.get(f"/contents/{LESSON}", headers=a).status_code == 200
        assert client.post(f"/study-progress/{LESSON}/flashcard-reviewed", headers=b).status_code == 404
        for user, auth in [(LESSON, a), (CONTROL, b)]:
            hits = rest.post("/rpc/match_chunks", headers=auth, json={"query_embedding": vector}).raise_for_status()
            assert [row["content_id"] for row in hits.json()] == [user]
            assert [row["id"] for row in client.get("/contents", headers=auth).json()["contents"]] == [user]
        assert rest.post("/rpc/match_chunks", headers=b, json={
            "query_embedding": vector, "filter_content_id": LESSON}).json() == []
        print("Direct REST foreign write, parent, answer key, guest and search checks passed")
        generate = "/generate-quiz"
        def job(user):
            return {"content_id": user, "request_id": str(uuid4())}

        with patch.object(settings, "usage_database_url", SecretStr("")):
            assert client.get("/ready").status_code == 503
            assert client.post(generate, headers=a, json=job(LESSON)).status_code == 503
            assert client.get(f"/contents/{LESSON}", headers=a).status_code == 200
            assert not calls
        assert client.get("/ready").status_code == 200
        print("Meter outage: readiness and generation 503, saved lesson 200, zero provider calls")

        waiting, resume = Event(), Event()

        def stalled_connection(*args, **kwargs):
            waiting.set()
            assert resume.wait(8), "saved read stalled behind the meter"
            raise psycopg.OperationalError("synthetic outage")

        # Both calls use the same TestClient portal and therefore the same event loop.
        with patch.object(psycopg, "connect", stalled_connection), ThreadPoolExecutor(1) as pool:
            blocked = pool.submit(client.post, generate, headers=a, json=job(LESSON))
            try:
                assert waiting.wait(8)
                assert client.get(f"/contents/{LESSON}", headers=a).status_code == 200
                assert not blocked.done()
            finally:
                resume.set()
            assert blocked.result().status_code == 503
            assert not calls
        print("Saved lesson returned 200 while the meter was stalled, before generation failed closed")

        assert client.post(generate, headers=b, json=job(LESSON)).status_code == 404
        assert client.post("/chat", headers=b, json=dict(job(LESSON), message="Hi", session_id="s")).status_code == 404
        assert client.post("/generate-flashcards", headers=b, json=job(LESSON)).status_code == 404
        assert not calls
        first, second = job(LESSON), job(CONTROL)
        def post(auth, data):
            with TestClient(app) as peer:
                return peer.post(generate, headers=auth, json=data)

        with ThreadPoolExecutor(2) as pool:
            accepted = [pool.submit(post, a, first), pool.submit(post, b, second)]
            try:
                assert ready.wait(10)
                assert post(a, job(LESSON)).status_code == 429
                assert post(a, first).status_code == 409
            finally:
                release.set()
            results = [future.result().raise_for_status().json() for future in accepted]
        assert post(a, first).json() == results[0]
        assert calls == ["generate", "generate"]
        assert subprocess.check_output([*sql, "select jobs,requests,tokens from study_usage.daily_usage where owner=''"]).strip() == b"2|2|34"
        print("Concurrent generation 200/200/429, in-flight duplicate 409, saved replay 200, two calls and 34 tokens")
        for user, auth, other, result in zip((LESSON, CONTROL), (a, b), (b, a), results):
            answer = dict(job(user), version_id=result["version_id"], answers={result["questions"][0]["id"]: "B"})
            assert client.post("/quiz/evaluate", headers=other, json=answer).status_code == 404
            assert client.post("/quiz/evaluate", headers=auth, json=answer).json()["score"] == 1
            assert client.get(f"/quiz/{user}", headers=auth).json()["latest_result"]["score"] == 1
            for table in ("quiz_attempts", "study_versions", "study_progress", "chat_history", "chunks", "quizzes"):
                rows = rest.get(f"/{table}?select=content_id", headers=auth).raise_for_status().json()
                assert [row["content_id"] for row in rows] == [user], table
        message = dict(job(LESSON), session_id="sample", message="Hi")
        for _ in range(2):
            assert '"done"' in client.post("/chat", headers=a, json=message).text
        assert calls[2:] == ["embed", "stream"]
        assert len(client.get(f"/chat/history/{LESSON}", headers=a).json()["messages"]) == 3
        assert client.delete(f"/chat/history/{LESSON}", headers=a).is_success
        assert not client.get(f"/chat/history/{LESSON}", headers=a).json()["messages"]
        upload = dict(a, **{"Idempotency-Key": str(uuid4())})
        payload = dict(url="https://youtu.be/abcdefghijk", transcript_text="Horizontal axis.", title="X")
        path = "/process-video-with-transcript"
        saved = client.post(path, headers=upload, json=payload).raise_for_status().json()["content_id"]
        assert client.post(path, headers=upload, json=payload).status_code == 409
        assert client.get(f"/contents/{saved}", headers=a).json()["status"] == "ready"
        assert client.get(f"/contents/{saved}", headers=b).status_code == 404
        assert subprocess.check_output([*sql, "select requests,tokens from study_usage.daily_usage where owner=''"]).strip() == b"5|52"
        print("Grading, history deletion, stream replay and background import confirmed, five calls and 52 tokens")
        retry, turn = job(LESSON), dict(job(LESSON), session_id="retry", message="Retry")
        Provider.fail = True
        assert client.post(generate, headers=a, json=retry).status_code == 500
        assert '"error"' in client.post("/chat", headers=a, json=turn).text
        Provider.fail = False
        recovered = client.post(generate, headers=a, json=retry).raise_for_status().json()
        assert client.get(f"/quiz/{LESSON}", headers=a).json() == recovered
        assert '"done"' in client.post("/chat", headers=a, json=turn).text
        assert len(client.get(f"/chat/history/{LESSON}", headers=a).json()["messages"]) == 2
        assert calls[5:] == ["failed generation", "embed", "stream", "generate", "embed", "stream"]
        print("Failed generation and interrupted chat retried with identical IDs and reloaded once")
        imported_passage = f"/contents/{saved}/passages/0"
        assert client.get(imported_passage, headers=a).json() == {"text": "Horizontal axis.", "page": None}
        assert client.delete(f"/contents/{saved}", headers=a).is_success
        assert client.get(imported_passage, headers=a).status_code == 404
        print("Source passage served only to its owner and returned 404 after lesson deletion.")
        from app.routers import study_materials
        from app.services.synthetic import synthetic_client
        from app.services.synthetic_lessons import COORDINATES

        generate_material = "/generate-study-material"
        notes_path = f"/study-material/{LESSON}/notes"
        create = {"content_id": LESSON, "request_id": str(uuid4()), "kind": "notes"}
        with patch.object(ai_service, "client", synthetic_client):
            notes = client.post(generate_material, headers=a, json=create).raise_for_status().json()
            usage = subprocess.check_output([*sql, "SELECT requests FROM study_usage.daily_usage WHERE owner='' "])
            assert client.post(generate_material, headers=a, json=create).json() == notes
            assert subprocess.check_output([*sql, "SELECT requests FROM study_usage.daily_usage WHERE owner='' "]) == usage
        assert client.get(notes_path, headers=a).json() == notes
        assert client.get(notes_path, headers=b).status_code == 404
        assert client.get(notes_path).status_code == 401
        assert client.post(generate_material, headers=b, json=create).status_code == 404
        invalid = {"title": "Invalid notes", "sections": [{"heading": "Axes", "points": [{"text": "X", "sources": [999]}]}]}
        with patch.object(study_materials, "generate_structured_json", return_value=invalid):
            failed = client.post(generate_material, headers=a, json={**create, "request_id": str(uuid4())})
        assert failed.status_code == 502 and client.get(notes_path, headers=a).json() == notes
        assert rest.post("/study_materials", headers=a, json={}).status_code in (401, 403)
        print("Notes stayed private, replayed with the original debit, and survived invalid regeneration.")
        schedule_path = f"/study-material/{LESSON}/schedule"
        request = {**create, "request_id": str(uuid4()), "kind": "schedule", "preferences": {
            "goal": "Recall what each axis measures", "start_date": "2027-01-03", "weekdays": [0, 2],
            "minutes": 25, "session_count": 3,
        }}
        with patch.object(ai_service, "client", synthetic_client):
            schedule = client.post(generate_material, headers=a, json=request).raise_for_status().json()
            assert client.post(generate_material, headers=a, json=request).json() == schedule
            changed = {**request, "preferences": {**request["preferences"], "minutes": 40}}
            assert client.post(generate_material, headers=a, json=changed).status_code == 409
        assert client.get(schedule_path, headers=b).status_code == 404
        assert [session["date"] for session in schedule["data"]["sessions"]] == ["2027-01-04", "2027-01-06", "2027-01-11"]
        assert all(session["minutes"] == 25 for session in schedule["data"]["sessions"])
        with patch.object(study_materials, "generate_structured_json", return_value={"title": "Incomplete", "sessions": []}):
            assert client.post(generate_material, headers=a, json={**request, "request_id": str(uuid4())}).status_code == 502
        assert client.get(schedule_path, headers=a).json() == schedule
        print("Schedule respected selected days and session lengths, stayed private, and survived failed regeneration.")
        rest.patch(f"/chunks?content_id=eq.{LESSON}&chunk_index=eq.0",
                   headers=a, json={"chunk_text": COORDINATES.pages[0]}).raise_for_status()
        rest.post("/chunks", headers=a, json=dict(content_id=LESSON, chunk_text=COORDINATES.pages[1],
                  chunk_index=1, embedding=vector)).raise_for_status()
        map_path = f"/study-material/{LESSON}/mind-map"
        request = {**create, "request_id": str(uuid4()), "kind": "mind-map"}
        with patch.object(ai_service, "client", synthetic_client):
            mind_map = client.post(generate_material, headers=a, json=request).raise_for_status().json()
            assert client.post(generate_material, headers=a, json=request).json() == mind_map
        assert client.get(map_path, headers=b).status_code == 404
        assert mind_map["data"]["branches"][0]["children"][0]["explanation"]["sources"] == [0]
        invalid = mind_map["data"]
        invalid = {**invalid, "branches": [invalid["branches"][0]] * 2}
        with patch.object(study_materials, "generate_structured_json", return_value=invalid):
            assert client.post(generate_material, headers=a, json={**request, "request_id": str(uuid4())}).status_code == 502
        assert client.get(map_path, headers=a).json() == mind_map
        print("Mind map linked both branch levels to the source, stayed private, and rejected duplicate branch labels.")
        graph_path = f"/study-material/{LESSON}/knowledge-graph"
        request = {**create, "request_id": str(uuid4()), "kind": "knowledge-graph"}
        with patch.object(ai_service, "client", synthetic_client):
            graph = client.post(generate_material, headers=a, json=request).raise_for_status().json()
            assert client.post(generate_material, headers=a, json=request).json() == graph
        assert client.get(graph_path, headers=b).status_code == 404
        relationship = graph["data"]["relationships"][0]
        assert relationship["evidence"]["sources"] == [0, 1]
        invalid = {**graph["data"], "relationships": [{**relationship, "target": "unknown-concept"}]}
        with patch.object(study_materials, "generate_structured_json", return_value=invalid):
            assert client.post(generate_material, headers=a, json={**request, "request_id": str(uuid4())}).status_code == 502
        assert client.get(graph_path, headers=a).json() == graph
        assert client.get(notes_path, headers=a).json() == notes
        assert client.get(schedule_path, headers=a).json() == schedule
        assert client.get(map_path, headers=a).json() == mind_map
        print("Knowledge graph stayed private, cited the relationship, and preserved the prior graph when a target was invalid.")


if __name__ == "__main__":
    with RestProxyServer((LOOPBACK, 0), Gateway) as proxy:
        os.environ.update(SUPABASE_URL=f"http://{LOOPBACK}:{proxy.server_port}", SUPABASE_ANON_KEY="synthetic",
                          GEMINI_API_KEY="synthetic")
        thread = Thread(target=proxy.serve_forever)
        thread.start()
        try:
            if len(sys.argv) == 1:
                run()
            else:
                from replacement import replacement
                replacement(LESSON, headers, Provider, release, sql)
        finally:
            proxy.shutdown()
            thread.join()
