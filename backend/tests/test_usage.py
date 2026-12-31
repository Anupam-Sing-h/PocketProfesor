import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from app import usage
from app.errors import PublicError
from app.provider_budget import EMBEDDING_BOUND_PER_INPUT, GENERATION_BOUND
from app.services import ai_service, embedding_service


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    path = tmp_path / "usage.sqlite3"
    # The offline suite runs without Docker. Production has no SQLite fallback.
    class OfflineCursor(sqlite3.Cursor):
        def execute(self, sql, params=()):
            return super().execute(sql.replace("%s", "?"), params)

        def executemany(self, sql, params):
            return super().executemany(sql.replace("%s", "?"), params)

    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE work (owner, path, request_id, kind, fingerprint, expires_at, lease,
                               completed, PRIMARY KEY(owner, path, request_id));
            CREATE TABLE daily_usage (day, owner, jobs, requests, tokens, upload_bytes,
                                      PRIMARY KEY(day, owner));
            CREATE TABLE pdf_batch_attempts (owner, path, request_id, first_chunk,
                                             PRIMARY KEY(owner, path, request_id, first_chunk));
            CREATE TABLE provider_spend_reservations (
                id TEXT PRIMARY KEY, reserved_at TEXT, owner TEXT, path TEXT, request_id TEXT, model TEXT, usd_nanos INTEGER
            );
        """)

    @contextmanager
    def transaction():
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db.cursor(OfflineCursor)

    monkeypatch.setattr(usage, "_transaction", transaction)
    monkeypatch.setattr(usage, "_now", lambda db: datetime.now(UTC))
    monkeypatch.setenv("USAGE_GLOBAL_GENERATION_CONCURRENCY", "2")
    return path


def read_usage(ledger):
    with closing(sqlite3.connect(ledger)) as database:
        return database.execute("""
            SELECT day, owner, jobs, requests, tokens, upload_bytes FROM daily_usage ORDER BY day, owner
        """).fetchall()


@pytest.mark.asyncio
async def test_unconfirmed_pdf_batch_cannot_dispatch_or_charge_again(ledger, monkeypatch):
    now = datetime(2026, 12, 27, 12, tzinfo=UTC)
    monkeypatch.setattr(usage, "_now", lambda _db: now)
    monkeypatch.setenv("USAGE_USER_DAILY_REQUESTS", "1")
    async with usage.reserve("student", usage.PDF_PATH, "pdf", 123, fingerprint="file"):
        async with usage.provider_attempt(16, pdf_batch=0) as confirm:
            confirm(8)
        # A worker can lose the response before the chunk insert commits.
    baseline = read_usage(ledger)
    assert baseline == [
        (now.date().isoformat(), "", 1, 1, 8, 123),
        (now.date().isoformat(), "student", 1, 1, 8, 123),
    ]

    async with usage.reserve("student", usage.PDF_PATH, "pdf", 123, fingerprint="file") as resumed:
        assert resumed.resuming_pdf and not resumed.replay
        with pytest.raises(PublicError) as problem:
            async with usage.provider_attempt(16, pdf_batch=0):
                pytest.fail("the previously charged batch was dispatched again")
        assert problem.value.code == "pdf_batch_uncertain"

    with pytest.raises(PublicError):
        async with usage.reserve("student", usage.PDF_PATH, "pdf", 123, fingerprint="other file"):
            pytest.fail("a different upload was accepted under the original ID")
    assert read_usage(ledger) == baseline


@pytest.mark.asyncio
async def test_pdf_rejects_short_embedding_batch(ledger, monkeypatch):
    provider = Mock()
    provider.models.embed_content.return_value = SimpleNamespace(embeddings=[SimpleNamespace(values=[0.25] * 768)])
    monkeypatch.setattr(embedding_service, "client", provider)
    async with usage.reserve("student", usage.PDF_PATH, "pdf", 50, fingerprint="file"):
        with pytest.raises(PublicError) as failure:
            await embedding_service.generate_pdf_batch(["page one", "page two"], 0)
    assert failure.value.code == "pdf_embedding_incomplete"
    provider.models.embed_content.assert_called_once()


def test_three_workers_share_two_generation_slots(ledger):
    gate = Barrier(3)

    def worker(owner):
        async def submit():
            try:
                async with usage.reserve(owner, "/generate-quiz", owner, 50):
                    async with usage.provider_attempt(20) as record:
                        record(15)
                    gate.wait(timeout=10)
                    return 200
            except PublicError as exc:
                gate.wait(timeout=10)
                return exc.status_code

        return asyncio.run(submit())

    with ThreadPoolExecutor(max_workers=3) as workers:
        assert sorted(workers.map(worker, ("a", "b", "c"))) == [200, 200, 429]
    _, global_owner, jobs, requests, tokens, upload = read_usage(ledger)[0]
    assert (global_owner, jobs, requests, tokens, upload) == ("", 2, 2, 30, 0)
    assert len(read_usage(ledger)) == 3


@pytest.mark.asyncio
async def test_one_import_and_generation_per_account_and_replay_spends_once(ledger):
    async with usage.reserve("a", "/generate-quiz", "r", 20, fingerprint="original"):
        with pytest.raises(PublicError) as second_generation:
            async with usage.reserve("a", "/chat", "parallel", 20):
                pytest.fail("same account admitted concurrent generation")
        assert second_generation.value.status_code == 429
        with pytest.raises(PublicError) as in_flight:
            async with usage.reserve("a", "/generate-quiz", "r", 20, fingerprint="original"):
                pytest.fail("in-flight replay admitted")
        assert in_flight.value.status_code == 409
        async with usage.reserve("a", "/process-pdf", "upload", 50):
            with pytest.raises(PublicError) as second_import:
                async with usage.reserve("a", "/process-video", "another", 50):
                    pytest.fail("same account admitted concurrent import")
            assert second_import.value.status_code == 429
        async with usage.provider_attempt(40) as record:
            record(10)

    previous = read_usage(ledger)
    async with usage.reserve("a", "/generate-quiz", "r", 20, fingerprint="original") as replay:
        assert replay.replay
        with pytest.raises(PublicError) as blocked:
            async with usage.provider_attempt(40):
                pytest.fail("a generation call was allowed on replay")
        assert blocked.value.status_code == 409
    with pytest.raises(PublicError) as mismatch:
        async with usage.reserve("a", "/generate-quiz", "r", 20, fingerprint="changed"):
            pytest.fail("different input reused a request ID")
    assert mismatch.value.status_code == 409
    with pytest.raises(PublicError) as upload:
        async with usage.reserve("a", "/process-pdf", "upload", 50):
            pytest.fail("an import was recreated")
    assert upload.value.status_code == 409
    assert read_usage(ledger) == previous
    async with usage.reserve("b", "/generate-quiz", "r", 20, fingerprint="original") as own:
        assert not own.replay


@pytest.mark.asyncio
async def test_reserves_retries_and_reconciles_even_malformed_results(ledger, monkeypatch):
    async def no_sleep(_delay):
        return None

    provider = Mock()
    provider.models.generate_content.side_effect = [
        httpx.ConnectError("unknown provider state"),
        SimpleNamespace(text="invalid", usage_metadata=SimpleNamespace(total_token_count=18)),
        SimpleNamespace(text='{"ok": true}', usage_metadata=SimpleNamespace(total_token_count=22)),
    ]
    monkeypatch.setattr(ai_service, "client", provider)
    monkeypatch.setattr(ai_service.asyncio, "sleep", no_sleep)
    estimate = usage.token_estimate("system", "user", output_tokens=ai_service.STRUCTURED_OUTPUT_TOKENS)
    async with usage.reserve("a", "/generate-quiz", "r", 20):
        assert await ai_service.generate_structured_json("system", "user") == {"ok": True}
    assert provider.models.generate_content.call_count == 3
    assert all(
        call.kwargs["config"].max_output_tokens == ai_service.STRUCTURED_OUTPUT_TOKENS
        for call in provider.models.generate_content.call_args_list
    )
    assert read_usage(ledger)[0][2:] == (1, 3, estimate + 18 + 22, 0)


@pytest.mark.asyncio
async def test_global_provider_limit_stops_retry_and_other_account(ledger, monkeypatch):
    async def no_sleep(_delay):
        return None

    monkeypatch.setenv("USAGE_GLOBAL_DAILY_REQUESTS", "1")
    monkeypatch.setattr(ai_service.asyncio, "sleep", no_sleep)
    provider = Mock()
    provider.models.generate_content.side_effect = httpx.ConnectError("unknown provider state")
    monkeypatch.setattr(ai_service, "client", provider)
    async with usage.reserve("a", "/generate-quiz", "r", 20):
        with pytest.raises(PublicError) as blocked_retry:
            await ai_service.generate_structured_json("system", "user")
        assert blocked_retry.value.status_code == 429
    with pytest.raises(PublicError) as blocked_account:
        async with usage.reserve("b", "/chat", "second", 20):
            pytest.fail("daily limit allowed another account")
    assert blocked_account.value.status_code == 429
    assert blocked_account.value.headers["X-Usage-Reset"].endswith("T00:00:00+00:00")
    assert provider.models.generate_content.call_count == 1


@pytest.mark.asyncio
async def test_spend_cap_keeps_uncertain_attempts_and_rolls_back_denied_batches(ledger, monkeypatch):
    async def no_sleep(_delay):
        return None

    cap = GENERATION_BOUND + EMBEDDING_BOUND_PER_INPUT
    monkeypatch.setattr(usage.settings, "provider_spend_cap_usd_nanos", cap)
    monkeypatch.setattr(ai_service.asyncio, "sleep", no_sleep)
    generation = Mock()
    generation.models.generate_content.side_effect = httpx.ReadTimeout("unknown outcome")
    embedding = Mock()
    embedding.models.embed_content.return_value = SimpleNamespace(embeddings=[SimpleNamespace(values=[0.25] * 768)])
    monkeypatch.setattr(ai_service, "client", generation)
    monkeypatch.setattr(embedding_service, "client", embedding)

    async with usage.reserve("first", "/generate-quiz", "quiz", 20):
        with pytest.raises(PublicError) as denied:
            await ai_service.generate_structured_json("system", "synthetic")
        assert denied.value.code == "provider_spend_limit"

    async with usage.reserve("second", usage.PDF_PATH, "pdf", 30, fingerprint="synthetic"):
        await embedding_service.generate_pdf_batch(["one passage"], 0)
        with pytest.raises(PublicError) as denied:
            await embedding_service.generate_pdf_batch(["next passage"], 1)
        assert denied.value.code == "provider_spend_limit"

    generation.models.generate_content.assert_called_once()
    embedding.models.embed_content.assert_called_once()
    with closing(sqlite3.connect(ledger)) as db:
        assert db.execute("SELECT owner, usd_nanos FROM provider_spend_reservations ORDER BY owner").fetchall() == [
            ("first", GENERATION_BOUND), ("second", EMBEDDING_BOUND_PER_INPUT),
        ]
        assert db.execute("SELECT first_chunk FROM pdf_batch_attempts").fetchall() == [(0,)]
    assert read_usage(ledger)[0][3] == 2


@pytest.mark.asyncio
async def test_spend_cap_refuses_unmetered_or_unpriced_dispatch(ledger, monkeypatch):
    monkeypatch.setattr(usage.settings, "provider_spend_cap_usd_nanos", GENERATION_BOUND)
    with pytest.raises(PublicError) as unmetered:
        async with usage.provider_attempt(1, model="gemini-3.5-flash-lite"):
            pytest.fail("unmetered dispatch was admitted")
    assert unmetered.value.code == "provider_reservation_required"

    async with usage.reserve("first", "/generate-quiz", "quiz", 20):
        with pytest.raises(PublicError) as unpriced:
            async with usage.provider_attempt(1, model="different-model"):
                pytest.fail("unpriced dispatch was admitted")
        assert unpriced.value.code == "provider_price_unavailable"
    assert read_usage(ledger)[0][3] == 0


@pytest.mark.asyncio
async def test_provider_pause_stops_calls_from_already_admitted_work(ledger, monkeypatch):
    provider = Mock()
    monkeypatch.setattr(embedding_service, "client", provider)
    async with usage.reserve("a", "/chat", "r", 20):
        before = read_usage(ledger)
        monkeypatch.setattr(usage.settings, "provider_work_paused", True)
        with pytest.raises(PublicError) as paused:
            await embedding_service.generate_query_embedding("synthetic")

    assert paused.value.code == "provider_work_paused"
    assert read_usage(ledger) == before
    provider.models.embed_content.assert_not_called()


@pytest.mark.asyncio
async def test_embedding_batch_and_stream_reconcile_their_own_reports(ledger, monkeypatch):
    embedding_provider = Mock()
    embedding_provider.models.embed_content.side_effect = [
        SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0], statistics=SimpleNamespace(token_count=3))]),
        SimpleNamespace(embeddings=[SimpleNamespace(values=[2.0])]),
    ]
    monkeypatch.setattr(embedding_service, "client", embedding_provider)
    async with usage.reserve("a", "/process-pdf", "r", 30):
        assert await embedding_service.generate_embeddings_batch(["abc", "def"], batch_size=1) == [[1.0], [2.0]]

    text_provider = Mock()
    text_provider.models.generate_content_stream.return_value = [
        SimpleNamespace(candidates=[SimpleNamespace(finish_reason=None)], text="fragment"),
        SimpleNamespace(candidates=[SimpleNamespace(finish_reason="STOP")], text=""),
        SimpleNamespace(candidates=[], text="", usage_metadata=SimpleNamespace(total_token_count=11)),
    ]
    monkeypatch.setattr(ai_service, "client", text_provider)
    async with usage.reserve("a", "/chat", "r", 20):
        assert [chunk async for chunk in ai_service.generate_stream("system", "user")] == ["fragment"]
    assert text_provider.models.generate_content_stream.call_args.kwargs["config"].max_output_tokens == 2_048
    assert read_usage(ledger)[0][2:] == (2, 3, 3 + usage.token_estimate("def") + 11, 30)


@pytest.mark.asyncio
async def test_budget_cannot_admit_an_attempt_without_its_full_estimate(ledger, monkeypatch):
    monkeypatch.setenv("USAGE_USER_DAILY_TOKENS", "2")
    provider = Mock()
    monkeypatch.setattr(embedding_service, "client", provider)
    async with usage.reserve("a", "/chat", "r", 20):
        with pytest.raises(PublicError) as error:
            await embedding_service.generate_query_embedding("four")
        assert error.value.status_code == 429
    provider.models.embed_content.assert_not_called()
    assert read_usage(ledger)[0][2:] == (1, 0, 0, 0)


@pytest.mark.asyncio
async def test_truncated_provider_results_are_charged_and_rejected(ledger, monkeypatch):
    text_provider = Mock()
    text_provider.models.generate_content.return_value = SimpleNamespace(
        text='{"ok": true}', candidates=[SimpleNamespace(finish_reason="MAX_TOKENS")],
        usage_metadata=SimpleNamespace(total_token_count=23),
    )
    monkeypatch.setattr(ai_service, "client", text_provider)
    async with usage.reserve("a", "/generate-quiz", "r", 20):
        with pytest.raises(RuntimeError, match="incomplete"):
            await ai_service.generate_structured_json("system", "user")

    embedding_provider = Mock()
    embedding_provider.models.embed_content.return_value = SimpleNamespace(embeddings=[
        SimpleNamespace(values=[1.0], statistics=SimpleNamespace(token_count=3, truncated=True))
    ])
    monkeypatch.setattr(embedding_service, "client", embedding_provider)
    async with usage.reserve("a", "/process-pdf", "r", 30):
        with pytest.raises(PublicError) as error:
            await embedding_service.generate_embedding("passage")
        assert error.value.status_code == 413
    assert read_usage(ledger)[0][2:] == (2, 2, 26, 30)


@pytest.mark.asyncio
async def test_expired_work_releases_slot_without_refunding_dispatched_attempt(ledger, monkeypatch):
    current = datetime(2030, 1, 1, 12, tzinfo=UTC)
    monkeypatch.setattr(usage, "_now", lambda db: current)
    ready = asyncio.Event()
    expired = asyncio.Event()

    async def abandoned():
        async with usage.reserve("a", "/chat", "abandoned", 20):
            async with usage.provider_attempt(30):
                pass
            ready.set()
            await expired.wait()
            with pytest.raises(PublicError) as stale:
                async with usage.provider_attempt(30):
                    pytest.fail("expired work could dispatch")
            assert stale.value.code == "study_request_expired"

    task = asyncio.create_task(abandoned())
    await ready.wait()
    current += timedelta(seconds=usage.LEASE_SECONDS + 1)
    async with usage.reserve("a", "/chat", "fresh", 20):
        async with usage.provider_attempt(20) as record:
            record(10)
    expired.set()
    await task
    assert read_usage(ledger)[0][2:] == (2, 2, 40, 0)


@pytest.mark.asyncio
async def test_daily_quota_resets_at_utc_midnight_and_attempt_settles_on_dispatch_day(ledger, monkeypatch):
    monkeypatch.setenv("USAGE_USER_DAILY_JOBS", "1")
    current = datetime(2030, 1, 1, 23, 59, 59, tzinfo=UTC)
    monkeypatch.setattr(usage, "_now", lambda db: current)

    async with usage.reserve("a", "/chat", "before", 20) as job:
        assert job.headers["X-Usage-Warning"] == "90"
        async with usage.provider_attempt(10) as record:
            current += timedelta(seconds=1)
            record(5)
        async with usage.provider_attempt(10) as record:
            record(7)
    async with usage.reserve("a", "/chat", "after", 20):
        pass
    assert [(row[0], *row[2:]) for row in read_usage(ledger) if row[1] == "a"] == [
        ("2030-01-01", 1, 1, 5, 0),
        ("2030-01-02", 1, 1, 7, 0),
    ]


@pytest.mark.asyncio
async def test_account_upload_byte_budget_is_checked_before_work(ledger, monkeypatch):
    monkeypatch.setenv("USAGE_USER_DAILY_UPLOAD_BYTES", "100")
    async with usage.reserve("a", "/process-pdf", "r", 75) as job:
        assert job.headers["X-Usage-Warning"] == "75"
    with pytest.raises(PublicError) as over:
        async with usage.reserve("a", "/process-pdf", "r2", 26):
            pytest.fail("daily upload byte limit was exceeded")
    assert over.value.status_code == 429
    async with usage.reserve("b", "/process-pdf", "r2", 26):
        pass
    assert read_usage(ledger)[0][2:] == (2, 0, 0, 101)

@pytest.mark.asyncio
async def test_stalled_meter_does_not_block_other_requests(monkeypatch):
    from threading import Event

    from pydantic import SecretStr

    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()

    def stall(*args, **kwargs):
        loop.call_soon_threadsafe(started.set)
        assert release.wait(3), "meter connection blocked the event loop"
        raise usage.psycopg.OperationalError("simulated outage")

    monkeypatch.setattr(usage.settings, "usage_database_url", SecretStr("postgresql://localhost/test"))
    monkeypatch.setattr(usage.psycopg, "connect", stall)

    async def submit():
        with pytest.raises(PublicError) as error:
            async with usage.reserve("a", "/generate-quiz", "blocked", 1):
                pytest.fail("unmetered dispatch")
        assert error.value.status_code == 503

    task = asyncio.create_task(submit())
    try:
        await asyncio.wait_for(started.wait(), 5)
    finally:
        release.set()
        await task
