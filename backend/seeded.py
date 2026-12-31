"""Run the real read endpoints against one synthetic, read-only REST fixture."""

import json
import os
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import jwt
import uvicorn
from fastapi import Request
from fastapi.responses import JSONResponse

SECRET = secrets.token_bytes(32)
HOST = "127.0.0.1"
LESSON = "10000000-0000-4000-8000-000000000001"
DECK = "10000000-0000-4000-8000-000000000011"
QUIZ = "10000000-0000-4000-8000-000000000012"
CREATED = "2026-01-01T00:00:00Z"
ROWS = {
    "contents": {
        "id": LESSON,
        "title": "Axes",
        "source_type": "pdf",
        "page_count": 1,
        "raw_text": "X is horizontal. Y is vertical.",
        "status": "ready",
        "created_at": CREATED,
    },
    "flashcards": {
        "id": 41,
        "stable_card_id": 41,
        "version_id": DECK,
        "content_id": LESSON,
        "front": "Horizontal axis?",
        "back": "X",
        "difficulty": "medium",
        "order_index": 0,
    },
    "quizzes": {
        "id": 42,
        "version_id": QUIZ,
        "content_id": LESSON,
        "question": "Vertical axis?",
        "options": ["A. X", "B. Y", "C. Both", "D. Neither"],
        "correct_answer": "B. Y",
        "explanation": "Y is vertical.",
        "order_index": 0,
    },
    "chat_history": {
        "id": "50000000-0000-4000-8000-000000000001",
        "content_id": LESSON,
        "session_id": "sample",
        "role": "user",
        "message": "Which axis is vertical?",
        "sources": [],
        "created_at": CREATED,
    },
    "study_progress": {
        "content_id": LESSON,
        "flashcards_reviewed": 1,
        "quiz_score": 37.5,
        "quiz_attempts": 2,
    },
}


class Seed(BaseHTTPRequestHandler):
    def reply(self, value):
        body = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path == "/rest/v1/rpc/app_ready":
            self.reply(True)
        else:
            self.send_error(405)

    def do_GET(self):
        try:
            claims = jwt.decode(self.headers.get("Authorization", "")[7:], SECRET, algorithms=["HS256"])
        except jwt.InvalidTokenError:
            self.send_error(401)
            return
        if self.path == "/auth/v1/user":
            self.reply({"role": "authenticated", "id": claims["sub"]})
            return
        if claims["sub"] != LESSON:
            self.reply([])
            return
        url = urlsplit(self.path)
        row = ROWS.get(url.path.removeprefix("/rest/v1/"))
        query = parse_qs(url.query)
        if url.path == "/rest/v1/study_versions":
            kind = "quiz" if query.get("kind") == ["eq.quiz"] else "flashcards"
            row = {"content_id": LESSON, "kind": kind, "id": QUIZ if kind == "quiz" else DECK, "active": "true"}
        elif url.path == "/rest/v1/quiz_attempts":
            row = {"version_id": QUIZ, "result": {"score": 0, "total": 1, "percentage": 0}}
        if not row:
            self.send_error(404)
            return
        matches = all(
            value == "eq." + str(row.get(key))
            for key, values in query.items()
            if key not in {"select", "order", "limit"}
            for value in values
        )
        self.reply([row] if matches else [])

    def log_message(self, *_args):
        pass


def main():
    if Path(".env").exists():
        raise SystemExit("Use a clean checkout without a backend .env for this demo.")
    with ThreadingHTTPServer((HOST, 0), Seed) as seed:
        os.environ.update(
            SUPABASE_URL=f"http://{HOST}:{seed.server_port}",
            SUPABASE_ANON_KEY="synthetic",
            FRONTEND_URL="http://127.0.0.1:3000",
            GEMINI_API_KEY="synthetic",
            YOUTUBE_COOKIES="",
            NO_PROXY=HOST,
            no_proxy=HOST,
        )
        from app.main import app
        from app.usage import meter_ready

        # This fixture rejects metered routes before dispatch.
        app.dependency_overrides[meter_ready] = lambda: True

        @app.post("/auth/v1/token")
        async def sample_session(request: Request):
            data = await request.json()
            identities = {"axes@example.invalid": LESSON, "empty@example.invalid": DECK}
            subject = identities.get(data.get("email"))
            if not subject or data.get("password") != "sample":
                return JSONResponse({"detail": "Unknown sample"}, status_code=401)
            token = jwt.encode({"sub": subject, "exp": int(time.time()) + 300}, SECRET, algorithm="HS256")
            return {"access_token": token}

        @app.get("/auth/v1/user")
        async def sample_user(request: Request):
            try:
                claims = jwt.decode(request.headers.get("authorization", "")[7:], SECRET, algorithms=["HS256"])
            except jwt.InvalidTokenError:
                return JSONResponse({"detail": "Invalid sample session"}, status_code=401)
            return {"id": claims["sub"], "role": "authenticated"}

        @app.post("/auth/v1/logout")
        async def sample_logout():
            return {}

        @app.middleware("http")
        async def read_only(request: Request, call_next):
            if request.method not in {"GET", "OPTIONS"} and request.url.path not in {"/auth/v1/token", "/auth/v1/logout"}:
                return JSONResponse({"detail": "Read-only sample"}, status_code=405)
            return await call_next(request)

        thread = Thread(target=seed.serve_forever)
        thread.start()
        try:
            uvicorn.run(app, host=HOST, port=8000, access_log=False)
        finally:
            seed.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
