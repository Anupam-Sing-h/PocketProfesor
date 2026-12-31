"""Destructive fixtures for the disposable, socket-only replacement database."""

import asyncio
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from unittest.mock import patch

import psycopg
from app import usage
from app.errors import PublicError
from pydantic import SecretStr


def snapshot(db):
    return (
        db.execute("SELECT * FROM study_usage.daily_usage ORDER BY day, owner").fetchall(),
        db.execute("SELECT * FROM study_usage.work ORDER BY owner, path, request_id").fetchall(),
    )


def race():
    barrier = Barrier(3)

    async def submit(user):
        try:
            async with usage.reserve(user, "/generate-quiz", "race", 1):
                async with usage.provider_attempt(10) as report:
                    report(12)
                barrier.wait(timeout=8)
                return 200
        except PublicError as exc:
            barrier.wait(timeout=8)
            assert exc.code == "study_concurrency_limit"
            return exc.status_code

    with ThreadPoolExecutor(3) as pool:
        assert sorted(pool.map(lambda user: asyncio.run(submit(user)), "abc")) == [200, 200, 429]


async def limits(db):
    now = datetime(2030, 1, 1, 23, 59, 59, tzinfo=UTC)
    with patch.object(usage, "_now", lambda cursor: now), patch.dict(
        os.environ, USAGE_USER_DAILY_UPLOAD_BYTES="8", USAGE_GLOBAL_DAILY_REQUESTS="1"
    ):
        async with usage.reserve("d", "/process-pdf", "before", 8):
            async with usage.provider_attempt(10) as report:
                now += timedelta(seconds=1)
                report(6)
            async with usage.provider_attempt(9):
                pass
            try:
                async with usage.provider_attempt(9):
                    raise AssertionError("retry exceeded daily cap")
            except PublicError as exc:
                assert exc.code == "daily_usage_limit"
        assert db.execute("""
            SELECT jobs, requests, tokens, upload_bytes FROM study_usage.daily_usage
            WHERE owner='d' ORDER BY day
        """).fetchall() == [(1, 1, 6, 8), (0, 1, 9, 0)]

        now += timedelta(days=1)
        async with usage.reserve("e", "/chat", "old", 0):
            now += timedelta(seconds=usage.LEASE_SECONDS + 1)
            async with usage.reserve("e", "/chat", "fresh", 0):
                pass
            try:
                async with usage.provider_attempt(1):
                    raise AssertionError("stale lease admitted")
            except PublicError as exc:
                assert exc.code == "study_request_expired"


async def unavailable():
    for url in ("", "postgresql://anon@/replacement?host=/work"):
        with patch.object(usage.settings, "usage_database_url", SecretStr(url)):
            try:
                async with usage.reserve("f", "/chat", "missing", 0):
                    raise AssertionError("work admitted without ledger access")
            except PublicError as exc:
                assert exc.status_code == 503


def restore(db):
    before = snapshot(db)
    # A fresh target receives the pre-ledger database first. Keep all writes
    # stopped until the private ledger archive is restored and compared.
    subprocess.run(["pg_dump", "-Fc", "-N", "study_usage", "-f", "app.dump"], check=True)
    subprocess.run(["pg_dump", "-Fc", "-n", "study_usage", "-f", "usage.dump"], check=True)
    subprocess.run(["createdb", "recovered"], check=True)
    command = ["pg_restore", "--exit-on-error", "--single-transaction", "-d", "recovered"]
    subprocess.run([*command, "app.dump"], check=True)
    with psycopg.connect(dbname="recovered", autocommit=True) as restored:
        assert restored.execute("SELECT count(*) FROM study_versions").fetchone() == (1,)
        assert restored.execute("SELECT to_regnamespace('study_usage')").fetchone() == (None,)
        subprocess.run([*command, "usage.dump"], check=True)
        assert snapshot(restored) == before
        assert not restored.execute(
            "SELECT has_schema_privilege('authenticated','study_usage','USAGE')"
        ).fetchone()[0]
        print("Recovery retained one quiz, all counters and leases, and denied authenticated access")


if __name__ == "__main__":
    assert os.environ["PGHOST"] == "/work" and os.environ["PGDATABASE"] == "replacement"
    with psycopg.connect(autocommit=True) as db:
        assert db.execute("SELECT inet_server_addr() IS NULL").fetchone() == (True,)
        assert db.execute("""
            SELECT jobs, requests, tokens FROM study_usage.daily_usage WHERE owner=''
        """).fetchall() == [(1, 1, 17)]
        for role in ("anon", "authenticated", "service_role", "authenticator"):
            assert db.execute("""
                SELECT has_schema_privilege(%s, 'study_usage', 'USAGE'),
                       pg_has_role(%s, 'study_meter', 'MEMBER')
            """, (role, role)).fetchone() == (False, False)
        assert not db.execute("SELECT has_table_privilege('study_meter','contents','SELECT')").fetchone()[0]
        original = snapshot(db)
        with db.transaction():
            db.execute("SELECT pg_advisory_xact_lock(734201, 1)")
            assert usage.meter_ready()
        print("Readiness passed with the accounting write lock held")
        asyncio.run(unavailable())
        assert snapshot(db) == original
        print("Missing or unauthorized meter returned 503 without changing usage. API roles excluded.")
        race()
        assert db.execute("""
            SELECT jobs, requests, tokens FROM study_usage.daily_usage WHERE owner=''
        """).fetchall() == [(3, 3, 41)]
        asyncio.run(limits(db))
        print("Three accounts shared two slots. UTC rollover, retry cap, reconciliation and lease expiry passed.")
        restore(db)
