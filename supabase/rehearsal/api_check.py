"""Exercise the restored fixture through FastAPI and isolated PostgREST."""

import asyncio
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Thread
import time


LOOPBACK = "127.0.0.1"
LESSON = "10000000-0000-4000-8000-000000000001"
CONTROL = "10000000-0000-4000-8000-000000000002"
MISSING = "10000000-0000-4000-8000-000000000003"


class RestProxy(BaseHTTPRequestHandler):
    prefix = "/rest/v1"
    routes = {
        "GET": {"/contents", "/flashcards", "/quizzes", "/study_progress", "/chat_history",
                "/study_versions", "/quiz_attempts", "/study_materials"},
        "POST": {"/rpc/match_chunks", "/rpc/activate_study_set", "/rpc/grade_quiz", "/rpc/library_content_page",
                 "/rpc/review_flashcard", "/rpc/study_material_passages", "/chat_history"},
    }

    def forward(self):
        target = self.path.removeprefix(self.prefix)
        if target == self.path or target.partition("?")[0] not in self.routes[self.command]:
            self.send_error(404)
            return

        length = self.headers.get("Content-Length", "0")
        if (
            not length.isascii() or not length.isdecimal() or len(length) > 4
            or "Transfer-Encoding" in self.headers
        ):
            self.send_error(400)
            return
        size = int(length)

        headers = {
            name: self.headers[name]
            for name in ("Authorization", "Accept", "Accept-Profile", "Content-Profile", "Content-Type", "Prefer")
            if name in self.headers
        }
        upstream = HTTPConnection(LOOPBACK, 3000, timeout=10)
        try:
            upstream.request(self.command, target, self.rfile.read(size) if size else None, headers)
            response = upstream.getresponse()
            body = response.read()
        except (HTTPException, OSError):
            self.send_error(502)
            return
        finally:
            upstream.close()

        self.send_response(response.status)
        for name in ("Content-Type", "Content-Range", "Preference-Applied"):
            value = response.getheader(name)
            if value is not None:
                self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = forward

    def log_message(self, *_args):
        pass


class RestProxyServer(ThreadingHTTPServer):
    def handle_error(self, *_args):
        pass


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def check_api():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.models.schemas import QuizAnswerRequest
    from app.services.vector_store import search_similar_chunks

    progress_path = f"/study-progress/{LESSON}"
    with TestClient(app, raise_server_exceptions=False) as client:
        client.get("/ready").raise_for_status()
        sql = ["psql", "-Xq", "-v", "ON_ERROR_STOP=1", "pp0_dst_0840a609", "-c"]
        subprocess.run([*sql, "REVOKE SELECT ON public.contents FROM service_role"], check=True)
        try:
            for _ in range(2):
                require(client.get("/ready").status_code == 503, "Readiness ignored access loss")
                require(client.get("/health").status_code == 200, "Liveness failed")
        finally:
            subprocess.run([*sql, "GRANT SELECT ON public.contents TO service_role"], check=True)
        client.get("/ready").raise_for_status()
        print("Restored database access: ready 200 -> 503 twice -> 200, health 200")
        history = client.get(f"/chat/history/{LESSON}").raise_for_status().json()
        require([m["role"] for m in history["messages"]] == ["user"], "Unexpected chat history")
        doc = client.get(f"/contents/{LESSON}").raise_for_status().json()
        deck = client.get(f"/flashcards/{LESSON}").raise_for_status().json()
        quiz = client.get(f"/quiz/{LESSON}").raise_for_status().json()
        require(
            (doc["id"], deck["content_id"], quiz["content_id"]) == (LESSON,) * 3,
            "Unexpected lesson identity",
        )
        card_ids = [item["id"] for item in deck["flashcards"]]
        question_ids = [item["id"] for item in quiz["questions"]]
        require(
            card_ids == [41] and question_ids == [42]
            and all(type(key) is int and abs(key) <= 2**53 - 1 for key in card_ids + question_ids),
            "Unexpected flashcard or quiz question IDs",
        )
        payload = json.dumps({"content_id": LESSON, "answers": {question_ids[0]: "B"},
                              "version_id": quiz["version_id"], "request_id": LESSON})
        require(
            json.loads(payload)["answers"] == {"42": "B"}
            and QuizAnswerRequest.model_validate_json(payload).answers == {42: "B"},
            "Quiz answer key did not round-trip",
        )

        control = client.get(f"/contents/{CONTROL}").raise_for_status().json()
        require(control["id"] == CONTROL, "Unexpected control identity")
        for path in (f"/contents/{MISSING}", f"/flashcards/{CONTROL}", f"/quiz/{MISSING}"):
            require(client.get(path).status_code == 404, "Expected a scoped 404 response")

        hits = asyncio.run(search_similar_chunks([1.0] + [0.0] * 767, LESSON, match_count=3))
        require(
            [(row["id"], row["content_id"], row["similarity"]) for row in hits] == [
                ("20000000-0000-4000-8000-000000000001", LESSON, 1.0),
                ("20000000-0000-4000-8000-000000000002", LESSON, 0.0),
            ],
            "Unexpected vector search results",
        )

        progress = {"content_id": LESSON, "flashcards_reviewed": 0, "quiz_score": 0, "quiz_attempts": 0}
        require(client.get(progress_path).raise_for_status().json() == progress, "Unexpected restored progress")
        reviewed = client.post(f"{progress_path}/flashcard-reviewed").raise_for_status().json()
        require(reviewed == {"status": "success", "flashcards_reviewed": 1}, "Unexpected review response")
        progress["flashcards_reviewed"] = 1
        require(client.get(progress_path).raise_for_status().json() == progress, "Unexpected updated progress")
        from study_check import run
        run(client, lambda label, passed: require(passed, label))


def main():
    require(
        sys.platform == "linux" and Path("/.dockerenv").is_file()
        and {name for _, name in socket.if_nameindex()} == {"lo"}
        and Path.cwd() == Path("/work") and not os.path.lexists(".env"),
        "API rehearsal requires an isolated Docker container with no .env",
    )
    logging.disable(logging.CRITICAL)
    import jwt

    token = jwt.encode(
        {"role": "service_role", "exp": int(time.time()) + 120},
        os.environ.pop("PGRST_JWT_SECRET"),
        algorithm="HS256",
    )
    with RestProxyServer((LOOPBACK, 0), RestProxy) as proxy:
        os.environ.update(
            SUPABASE_URL=f"http://{LOOPBACK}:{proxy.server_port}",
            SUPABASE_SERVICE_KEY=token,
            GEMINI_API_KEY="test-dummy-key",
            NO_PROXY=LOOPBACK,
            no_proxy=LOOPBACK,
        )
        thread = Thread(target=proxy.serve_forever)
        thread.start()
        try:
            check_api()
        finally:
            proxy.shutdown()
            thread.join()
    print("FastAPI/PostgREST reads passed: card=41 question=42, scoped 404s, quiz key")
    print("FastAPI/PostgREST match_chunks passed: 2 scoped hits")
    print("Study transactions, grading, chat faults and progress passed")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Local API rehearsal failed") from None
