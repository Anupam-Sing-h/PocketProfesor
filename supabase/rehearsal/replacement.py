"""Run each request in a fresh process with a separate ephemeral filesystem path."""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient


def replacement(lesson, headers, provider, release, sql):
    from app.main import app
    from app.services import ai_service

    step = sys.argv[1]
    os.environ.update(USAGE_GLOBAL_DAILY_REQUESTS="1", USAGE_DB_PATH=f"/work/{step}.sqlite3")
    user = "30000000-0000-4000-8000-000000000003"
    if step == "first":
        subprocess.run([*sql, f"""
            INSERT INTO auth.users(id) VALUES ('{user}');
            INSERT INTO contents(owner_id,id,title,source_type,raw_text,status)
            VALUES ('{user}','{lesson}','Axes','pdf','X axis','ready');
        """], check=True)

    class Counted(provider):
        def generate_content(self, **kwargs):
            with Path("attempts").open("a") as log:
                log.write("call\n")
            return super().generate_content(**kwargs)

    release.set()
    ai_service.client = SimpleNamespace(models=Counted())
    request_id = user if step != "new" else lesson
    with TestClient(app) as client:
        if step == "paused":
            before = subprocess.check_output([*sql, "SELECT to_jsonb(t) FROM study_usage.daily_usage t ORDER BY day, owner"])
            saved = client.get(f"/quiz/{lesson}", headers=headers(user)).raise_for_status().json()
            assert saved["version_id"] == Path("version").read_text()
            blocked = client.post("/generate-quiz", headers=headers(user),
                                  json={"content_id": lesson, "request_id": lesson})
            assert blocked.status_code == 503 and blocked.json()["error_code"] == "provider_work_paused"
        response = client.post("/generate-quiz", headers=headers(user),
                               json={"content_id": lesson, "request_id": request_id})
    if step == "first":
        Path("version").write_text(response.raise_for_status().json()["version_id"])
    if step in {"replay", "paused"}:
        assert response.raise_for_status().json()["version_id"] == Path("version").read_text()
    attempts = len(Path("attempts").read_text().splitlines())
    versions = int(subprocess.check_output([*sql, f"SELECT count(*) FROM study_versions WHERE owner_id='{user}'"]))
    print(f"{step} HTTP {response.status_code}, provider calls {attempts}, SQL versions {versions}")
    if step == "paused":
        assert attempts == versions == 1
        assert before == subprocess.check_output([*sql, "SELECT to_jsonb(t) FROM study_usage.daily_usage t ORDER BY day, owner"])
        print("Provider stop rejected new work at HTTP 503. Saved quiz, replay, and usage stayed intact.")
    if step == "new":
        passed = (
            response.status_code == 429 and response.json().get("error_code") == "daily_usage_limit"
            and attempts == versions == 1
        )
        print("Daily budget error:", response.json().get("error_code"))
        print("VERIFIED replacement" if passed else "NOT VERIFIED")
        assert passed
