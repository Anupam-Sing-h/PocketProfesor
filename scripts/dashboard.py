"""Probe the built Next.js dashboard and its API requests using only loopback."""

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
LESSON = "10000000-0000-4000-8000-000000000001"


def get(port, path, headers=None):
    connection = HTTPConnection(HOST, port, timeout=10)
    try:
        connection.request("GET", path, headers=headers or {})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{path} returned HTTP {response.status}")
        return response.read()
    finally:
        connection.close()


@contextmanager
def server(folder, command, port, path):
    process = subprocess.Popen(command, cwd=ROOT / folder)
    try:
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError(f"{folder} exited during startup")
            try:
                get(port, path)
                break
            except ConnectionRefusedError:
                time.sleep(0.25)
        else:
            raise RuntimeError(f"{folder} startup timed out")
        yield
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def main():
    for port in (3000, 8000):
        with socket.socket() as probe:
            probe.bind((HOST, port))
    os.environ.update(SEEDED_DEMO="1", BACKEND_URL=f"http://{HOST}:8000")
    next_start = ["node", "node_modules/next/dist/bin/next", "start", "-H", HOST, "-p", "3000"]
    with (
        server("backend", [sys.executable, "seeded.py"], 8000, "/ready"),
        server("frontend", next_start, 3000, f"/study/{LESSON}"),
    ):
        with closing(HTTPConnection(HOST, 8000, timeout=10)) as connection:
            connection.request("POST", "/auth/v1/token?grant_type=password",
                               json.dumps({"email": "axes@example.invalid", "password": "sample"}),
                               {"Content-Type": "application/json"})
            token = json.loads(connection.getresponse().read())["access_token"]
        headers = {"Authorization": "Bearer " + token}
        for route, key, expected in [
            ("contents", "title", "Axes"),
            ("flashcards", "flashcards", 41),
            ("quiz", "questions", 42),
            ("chat/history", "messages", "50000000-0000-4000-8000-000000000001"),
            ("study-progress", "quiz_score", 37.5),
        ]:
            value = json.loads(get(3000, f"/api/{route}/{LESSON}", headers))[key]
            if isinstance(value, list):
                value = value[0]["id"]
            if value != expected:
                raise RuntimeError(f"Unexpected seed for {route}")
            print(f"Dashboard {route} returned 200 and matched the seed")


if __name__ == "__main__":
    main()
