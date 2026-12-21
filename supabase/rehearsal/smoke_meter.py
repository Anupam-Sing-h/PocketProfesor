"""Check quiz replay and durable quotas in the isolated Step 3 rehearsal."""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID, uuid4

from smoke_guard import install, verify
from smoke_ids import CONTENT, USER_A, USER_B

METER_URL = "postgresql://api_meter@/pp_stage?host=/work"
REST_URL = "http://127.0.0.1:3000"
QUIZ_TOKENS = 17
OWNERS = (USER_A, USER_B, "")


class MeterCheckFailed(Exception):
    pass


def require(condition, message):
    if not condition:
        raise MeterCheckFailed(message)


def connect_meter():
    import psycopg

    require(
        os.environ.get("USAGE_DATABASE_URL") == METER_URL,
        "Unexpected meter destination",
    )
    return psycopg.connect(
        METER_URL, connect_timeout=3, options="-c statement_timeout=4000"
    )


def utc_day(db):
    return (
        db.execute("SELECT (clock_timestamp() AT TIME ZONE 'UTC')::date")
        .fetchone()[0]
        .isoformat()
    )


def check_usage(db, day, requests):
    require(utc_day(db) == day, "Meter run crossed midnight UTC")
    rows = db.execute("""
        SELECT day::text, owner, jobs, requests, tokens, upload_bytes FROM study_usage.daily_usage
    """).fetchall()
    expected = [
        (day, owner, count, count, count * QUIZ_TOKENS, 0)
        for owner, count in zip(OWNERS, requests, strict=True)
        if count
    ]
    require(sorted(rows) == sorted(expected), "Unexpected durable meter totals")
    active = db.execute(
        "SELECT count(*) FROM study_usage.work WHERE expires_at > 0"
    ).fetchone()[0]
    require(active == 0, "Meter retained an active lease")
    observed_requests = {row[1]: row[3] for row in rows}
    return tuple(observed_requests.get(owner, 0) for owner in OWNERS), sum(
        row[4] for row in rows if row[1] == ""
    )


def check_meter_privileges(db):
    from psycopg.errors import InsufficientPrivilege

    require(
        db.execute("""
        SELECT session_user = 'api_meter' AND current_user = 'study_meter'
            AND current_database() = 'pp_stage' AND inet_server_addr() IS NULL
    """).fetchone()
        == (True,),
        "Meter read used an unexpected identity or database",
    )
    require(
        db.execute("""
        SELECT NOT has_schema_privilege('authenticated', 'study_usage', 'USAGE')
            AND NOT pg_has_role('authenticated', 'study_meter', 'MEMBER')
            AND NOT EXISTS (
                SELECT FROM (VALUES ('study_usage.daily_usage'), ('study_usage.work')) AS ledger(name)
                WHERE has_table_privilege('authenticated', name, 'SELECT, INSERT, UPDATE, DELETE')
            )
    """).fetchone()
        == (True,),
        "Authenticated role can access the meter",
    )
    require(
        db.execute("""
        SELECT NOT has_any_column_privilege(session_user, 'public.contents', 'SELECT, INSERT, UPDATE')
            AND NOT has_any_column_privilege(current_user, 'public.contents', 'SELECT, INSERT, UPDATE')
            AND NOT has_table_privilege(session_user, 'public.contents', 'DELETE')
            AND NOT has_table_privilege(current_user, 'public.contents', 'DELETE')
    """).fetchone()
        == (True,),
        "Meter login or role can access lessons",
    )
    try:
        with db.transaction():
            db.execute("SELECT id FROM public.contents LIMIT 1")
    except InsufficientPrivilege:
        return
    raise MeterCheckFailed("Meter role can read lessons")


def rest_headers(headers):
    return {"Authorization": headers["Authorization"], "apikey": "synthetic"}


def check_versions(rest, sessions, versions):
    for owner, headers in sessions.items():
        response = rest.get(
            "/study_versions",
            headers=rest_headers(headers),
            params={"select": "owner_id,content_id,id,kind,request_id,active"},
        )
        expected = [versions[owner]] if owner in versions else []
        require(
            response.status_code == 200 and response.json() == expected,
            "Saved quiz versions differ from the generation results",
        )


def run_batch(payload):
    from app.config import settings
    from fastapi.testclient import TestClient
    from httpx import Client

    require(settings.synthetic, "Meter process requires the synthetic profile")
    from app.main import app
    from app.services.synthetic import synthetic_client

    sessions, versions = payload["sessions"], payload["versions"]
    prior_calls = payload["prior_calls"]
    require(not synthetic_client.models.counts(), "Provider counter is not fresh")
    with (
        connect_meter() as db,
        Client(base_url=REST_URL, trust_env=False, timeout=5) as rest,
        TestClient(app, raise_server_exceptions=False) as client,
    ):
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL ROLE study_meter")
        if prior_calls == 0:
            check_meter_privileges(db)
            check_usage(db, payload["day"], (0, 0, 0))
            check_versions(rest, sessions, versions)
            for headers in sessions.values():
                denied = rest.get(
                    "/daily_usage",
                    headers={**rest_headers(headers), "Accept-Profile": "study_usage"},
                )
                require(
                    denied.status_code == 406
                    and denied.json().get("code") == "PGRST106",
                    "PostgREST exposed the private usage schema",
                )

        for label, owner, body, status, requests in payload["steps"]:
            response = client.post("/generate-quiz", headers=sessions[owner], json=body)
            require(
                response.status_code == status,
                f"{label} returned HTTP {response.status_code}, expected {status}",
            )
            if status == 429:
                require(
                    response.json().get("error_code") == "daily_usage_limit",
                    f"{label} missed the daily limit",
                )
            if status == 200:
                quiz = response.json()
                require(
                    quiz["content_id"] == CONTENT[owner] and len(quiz["questions"]) == 8,
                    f"{label} returned the wrong quiz",
                )
                version = {
                    "owner_id": owner,
                    "content_id": CONTENT[owner],
                    "id": str(UUID(quiz["version_id"])),
                    "kind": "quiz",
                    "request_id": body["request_id"],
                    "active": True,
                }
                require(
                    versions.setdefault(owner, version) == version,
                    f"{label} changed the saved version",
                )
            calls = synthetic_client.models.counts()
            new_calls = requests[-1] - prior_calls
            require(
                calls == ({"quiz": new_calls} if new_calls else {}),
                f"{label} dispatched unexpected provider calls",
            )
            counters, tokens = check_usage(db, payload["day"], requests)
            check_versions(rest, sessions, versions)
            verify()
            print(
                json.dumps(
                    {
                        "evidence": f"{label} HTTP {status}, SQL requests A/B/shared "
                        f"{'/'.join(map(str, counters))}, synthetic calls {prior_calls + calls.get('quiz', 0)}, "
                        f"shared tokens {tokens}"
                    }
                )
            )
    return versions


def child_batch(payload, user_cap):
    env = {
        **os.environ,
        "USAGE_USER_DAILY_REQUESTS": str(user_cap),
        "USAGE_GLOBAL_DAILY_REQUESTS": "2",
        "USAGE_USER_DAILY_JOBS": "10",
        "USAGE_GLOBAL_DAILY_JOBS": "10",
        "USAGE_USER_DAILY_TOKENS": "1000000",
        "USAGE_GLOBAL_DAILY_TOKENS": "1000000",
    }
    try:
        child = subprocess.run(
            [sys.executable, "-Bu", str(Path(__file__).resolve())],
            check=False,
            env=env,
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=45,
        )
    except subprocess.TimeoutExpired:
        raise MeterCheckFailed("Meter process timed out") from None
    result = None
    for line in child.stdout.splitlines():
        record = json.loads(line)
        if "evidence" in record:
            print(record["evidence"], flush=True)
        if "failure" in record:
            raise MeterCheckFailed(record["failure"])
        if "versions" in record:
            result = record["versions"]
    require(
        child.returncode == 0 and result is not None,
        "Meter process failed without a result",
    )
    return result


def exercise(a, b):
    with connect_meter() as db:
        day = utc_day(db)
    first = {"content_id": CONTENT[USER_A], "request_id": str(uuid4())}
    second = {"content_id": CONTENT[USER_B], "request_id": str(uuid4())}
    initial = {
        "day": day,
        "sessions": {USER_A: a, USER_B: b},
        "versions": {},
        "prior_calls": 0,
        "steps": [
            (
                "A requests B's lesson",
                USER_A,
                {"content_id": CONTENT[USER_B], "request_id": str(uuid4())},
                404,
                (0, 0, 0),
            ),
            ("A generates", USER_A, first, 200, (1, 0, 1)),
        ],
    }
    versions = child_batch(initial, user_cap=1)
    versions = child_batch(
        {
            **initial,
            "versions": versions,
            "prior_calls": 1,
            "steps": [
                ("A replays after restart", USER_A, first, 200, (1, 0, 1)),
                (
                    "A reaches the account cap",
                    USER_A,
                    {**first, "request_id": str(uuid4())},
                    429,
                    (1, 0, 1),
                ),
                ("B generates", USER_B, second, 200, (1, 1, 2)),
            ],
        },
        user_cap=1,
    )
    versions = child_batch(
        {
            **initial,
            "versions": versions,
            "prior_calls": 2,
            "steps": [
                (
                    "B reaches the shared cap after restart",
                    USER_B,
                    {**second, "request_id": str(uuid4())},
                    429,
                    (1, 1, 2),
                ),
            ],
        },
        user_cap=2,
    )
    require(
        set(versions) == {USER_A, USER_B}
        and versions[USER_A]["id"] != versions[USER_B]["id"],
        "Expected two distinct saved versions",
    )
    print(
        "Meter readback found two saved versions, zero active leases, and both privilege boundaries held",
        flush=True,
    )


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        install()
        versions = run_batch(json.load(sys.stdin))
        verify()
        print(json.dumps({"versions": versions}))
    except MeterCheckFailed as exc:
        print(json.dumps({"failure": str(exc)}))
        sys.exit(1)
    except Exception as exc:  # noqa: BLE001 - Keep worker diagnostics free of request details.
        print(json.dumps({"failure": f"Meter process raised {type(exc).__name__}"}))
        sys.exit(1)
