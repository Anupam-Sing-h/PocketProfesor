"""Daily usage and work reservations for API processes sharing a PostgreSQL ledger."""

import os
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.errors import PublicError, log_failure
from app.limits import STUDY_MATERIAL_PATH
from app.provider_budget import reservation_cost

LEASE_SECONDS = 900
PROVIDER_TIMEOUT_MS = 60_000
PDF_PATH = "/process-pdf"
IMPORT_PATHS = frozenset({PDF_PATH, "/process-video", "/process-video-with-transcript"})
REPLAY_PATHS = frozenset({"/chat", "/generate-flashcards", "/generate-quiz", STUDY_MATERIAL_PATH})
METRICS = ("jobs", "requests", "tokens", "upload_bytes")
LIMITS = {
    "USER": (20, 80, 1_000_000, 64 * 1024**2),
    "GLOBAL": (120, 240, 5_000_000, 256 * 1024**2),
}


def _now(database) -> datetime:
    return database.execute("SELECT clock_timestamp()").fetchone()[0].astimezone(UTC)


def _limit(name: str, default: int) -> int:
    value = int(os.getenv(f"USAGE_{name}", str(default)))
    if value < 1:
        raise ValueError(f"USAGE_{name} must be positive")
    return value


@contextmanager
def _transaction(*, read_only: bool = False):
    """Serialize short read/check/write operations, never the provider call."""
    url = settings.usage_database_url.get_secret_value().strip()
    if not url.startswith(("postgresql://", "postgres://")):
        raise PublicError(503, "Usage accounting is unavailable.")
    try:
        with psycopg.connect(url, connect_timeout=3, prepare_threshold=None) as connection:
            with connection.cursor() as database:
                database.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                if read_only:
                    database.execute("SET TRANSACTION READ ONLY")
                database.execute("SET LOCAL ROLE study_meter")
                database.execute("SET LOCAL search_path = pg_catalog, study_usage, pg_temp")
                database.execute("SET LOCAL lock_timeout = '2s'")
                database.execute("SET LOCAL statement_timeout = '4s'")
                # Every mutation includes a global budget or lease. Take one transaction
                # lock before reading either, then use fresh READ COMMITTED snapshots.
                if not read_only:
                    database.execute("SELECT pg_advisory_xact_lock(734201, 1)")
                yield database
    except psycopg.Error as exc:
        log_failure("Usage accounting", exc)
        raise PublicError(503, "Usage accounting is unavailable.") from None


def meter_ready() -> bool:
    try:
        with _transaction(read_only=True) as database:
            database.execute("SELECT 1 FROM work, daily_usage, pdf_batch_attempts LIMIT 0")
            if settings.provider_spend_cap_usd_nanos is not None:
                database.execute("SELECT 1 FROM provider_spend_reservations LIMIT 0")
                can_reserve, = database.execute(
                    "SELECT has_table_privilege('provider_spend_reservations', 'INSERT')"
                ).fetchone()
                if not can_reserve:
                    return False
            return database.execute("""
                SELECT has_table_privilege('pdf_batch_attempts', 'INSERT')
                    AND coalesce(has_function_privilege(to_regprocedure(
                        'study_usage.open_pdf_import(text,text,text,text,boolean)'), 'EXECUTE'), false)
                    AND coalesce(has_function_privilege(to_regprocedure(
                        'study_usage.write_pdf_checkpoint(text,text,text,text,jsonb)'), 'EXECUTE'), false)
                    AND coalesce(has_function_privilege(to_regprocedure(
                        'study_usage.publish_study_material(uuid,uuid,text,uuid,text,jsonb,uuid[])'), 'EXECUTE'), false)
                    AND bool_and(has_table_privilege(relation, 'INSERT')
                                 AND has_table_privilege(relation, 'UPDATE'))
                FROM (VALUES ('work'), ('daily_usage')) AS ledger(relation)
            """).fetchone()[0]
    except PublicError:
        return False


def _update_usage(database, day: str, owner: str, counts: tuple[int, int, int, int]) -> None:
    if counts[2] < 0:
        # A negative INSERT would violate the check constraint before ON CONFLICT.
        changed = database.execute(
            "UPDATE daily_usage SET tokens = tokens + %s WHERE day = %s AND owner IN (%s, '')",
            (counts[2], day, owner),
        ).rowcount
        if changed != 2:
            raise PublicError(503, "Usage accounting is unavailable.")
        return
    database.executemany("""
        INSERT INTO daily_usage VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (day, owner) DO UPDATE SET
            jobs = daily_usage.jobs + excluded.jobs,
            requests = daily_usage.requests + excluded.requests,
            tokens = daily_usage.tokens + excluded.tokens,
            upload_bytes = daily_usage.upload_bytes + excluded.upload_bytes
    """, [(day, subject, *counts) for subject in (owner, "")])


def _check_usage(
    database, now: datetime, owner: str, counts: tuple[int, int, int, int], headers: dict[str, str]
) -> None:
    reset = datetime.combine(now.date() + timedelta(days=1), time.min, UTC)
    warning = 0
    for subject, scope in ((owner, "USER"), ("", "GLOBAL")):
        current = database.execute("""
            SELECT jobs, requests, tokens, upload_bytes FROM daily_usage WHERE day = %s AND owner = %s
        """, (now.date().isoformat(), subject)).fetchone() or (0, 0, 0, 0)
        for metric, default, used, requested in zip(METRICS, LIMITS[scope], current, counts, strict=True):
            limit = _limit(f"{scope}_DAILY_{metric.upper()}", default)
            if requested and used + requested > limit:
                raise PublicError(
                    429, "The daily study limit has been reached. Try again after midnight UTC.",
                    code="daily_usage_limit",
                    headers={"Retry-After": str(max(1, int((reset - now).total_seconds()) + 1)),
                             "X-Usage-Reset": reset.isoformat()},
                )
            percent = (used + requested) * 100 // limit
            warning = max(warning, *(level for level in (0, 50, 75, 90) if percent >= level))
    if warning:
        headers.update({"X-Usage-Warning": str(warning), "X-Usage-Reset": reset.isoformat()})


def _duplicate() -> PublicError:
    return PublicError(
        409, "This request ID has already been used.", code="duplicate_study_request"
    )


@dataclass
class Reservation:
    owner: str
    path: str
    request_id: str
    replay: bool = False
    resuming_pdf: bool = False
    pdf_ready: bool = False
    pdf_job: dict | None = None
    lease: str = field(default_factory=lambda: uuid4().hex)
    chat_saved: bool = False
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def key(self) -> tuple[str, str, str]:
        return self.owner, self.path, self.request_id


_current: ContextVar[Reservation | None] = ContextVar("usage_reservation", default=None)


def _require_provider_work_enabled() -> None:
    if settings.provider_work_paused:
        raise PublicError(503, "New study processing is paused. You can still open saved study material.",
                          code="provider_work_paused")


def confirm_chat_saved() -> None:
    if reservation := _current.get():
        reservation.chat_saved = True


def pdf_reservation() -> Reservation:
    reservation = _current.get()
    if reservation is None or reservation.path != PDF_PATH:
        raise RuntimeError("PDF ingestion requires an active reservation")
    return reservation


async def publish_study_material(content_id, kind, payload, sources) -> int:
    reservation = _current.get()
    if reservation is None or reservation.path != STUDY_MATERIAL_PATH or reservation.replay:
        raise RuntimeError("Study material publication requires a new reservation")

    def publish():
        with _transaction() as database:
            version, = database.execute(
                "SELECT study_usage.publish_study_material(%s, %s, %s, %s, %s, %s, %s::uuid[])",
                (reservation.owner, content_id, kind, reservation.request_id, reservation.lease, Jsonb(payload), sources),
            ).fetchone()
        return version

    version = await run_in_threadpool(publish)
    if version is None:
        raise PublicError(409, "The lesson or source passages changed during generation.")
    return version


def _open_pdf_import(database, reservation: Reservation, fingerprint: str, *, create: bool) -> dict:
    job, = database.execute(
        "SELECT study_usage.open_pdf_import(%s, %s, %s, %s, %s)",
        (reservation.owner, reservation.request_id, fingerprint, None if reservation.replay else reservation.lease, create),
    ).fetchone()
    if job is None:
        # Historic requests may have lost their job before this migration.
        # Absence cannot distinguish that case from an intentional deletion.
        raise PublicError(404, "This PDF import is no longer available.", code="pdf_import_unavailable")
    return job


def _pdf_checkpoint(reservation: Reservation, action: str, payload: dict | None = None) -> None:
    with _transaction() as database:
        result, = database.execute(
            "SELECT study_usage.write_pdf_checkpoint(%s, %s, %s, %s, %s)",
            (reservation.owner, reservation.request_id, reservation.lease, action, Jsonb(payload)),
        ).fetchone()
        if result == "lease_lost":
            raise PublicError(409, "This PDF worker no longer owns the upload.", code="pdf_lease_lost")
        if result != "ok":
            raise PublicError(409, "The PDF checkpoint is incomplete or no longer available.",
                              code="pdf_checkpoint_conflict")


def _admit(owner, path, request_id, size, fingerprint, *, pdf_job=False) -> Reservation:
    reservation = Reservation(owner, path, request_id)
    kind = "import" if path in IMPORT_PATHS else "generation"
    with _transaction() as database:
        now = _now(database)
        timestamp = now.timestamp()
        existing = database.execute("""
            SELECT fingerprint, expires_at, completed FROM work WHERE owner = %s AND path = %s AND request_id = %s
        """, reservation.key).fetchone()
        if existing:
            if (existing[1] > timestamp or path not in REPLAY_PATHS | {PDF_PATH}
                    or not fingerprint or existing[0] != fingerprint):
                raise _duplicate()
            reservation.resuming_pdf = path == PDF_PATH
            reservation.replay = bool(existing[2])
        if not reservation.replay:
            upload_bytes = size if path in IMPORT_PATHS else 0
            if not reservation.resuming_pdf:
                _require_provider_work_enabled()
                # Resume can finish from saved chunks even when the provider budget is exhausted.
                _check_usage(database, now, owner, (1, 1, 1, upload_bytes), reservation.headers)
            account_active, global_active = database.execute("""
                SELECT COALESCE(SUM(CASE WHEN owner = %s THEN 1 ELSE 0 END), 0), COUNT(*) FROM work WHERE kind = %s AND expires_at > %s
            """, (owner, kind, timestamp)).fetchone()
            if account_active >= 1 or global_active >= _limit(f"GLOBAL_{kind.upper()}_CONCURRENCY", 2):
                raise PublicError(
                    429, "Too many study jobs are running. Try again shortly.",
                    code="study_concurrency_limit", headers={"Retry-After": "1"},
                )
            database.execute(
                """INSERT INTO work VALUES (%s, %s, %s, %s, %s, %s, %s, false)
                   ON CONFLICT (owner, path, request_id) DO UPDATE SET
                       expires_at = excluded.expires_at, lease = excluded.lease""",
                (*reservation.key, kind, fingerprint, timestamp + LEASE_SECONDS, reservation.lease),
            )
            if not reservation.resuming_pdf:
                _update_usage(database, now.date().isoformat(), owner, (1, 0, 0, upload_bytes))
        if pdf_job:
            reservation.pdf_job = _open_pdf_import(database, reservation, fingerprint, create=existing is None)
    return reservation


def _finish(reservation: Reservation, completed: bool) -> None:
    with _transaction() as database:
        database.execute(
            """UPDATE work SET expires_at = 0, completed = completed OR %s
               WHERE owner = %s AND path = %s AND request_id = %s AND lease = %s""",
            (completed, *reservation.key, reservation.lease),
        )


@asynccontextmanager
async def reserve(owner: str, path: str, request_id: str, size: int, *, fingerprint: str | None = None,
                  pdf_job: bool = False):
    """Reserve an authenticated ASGI dispatch through its stream or background work."""
    if not owner or not request_id or size < 0 or path not in IMPORT_PATHS | REPLAY_PATHS:
        raise ValueError("Invalid usage reservation")
    if pdf_job and (path != PDF_PATH or not fingerprint):
        raise ValueError("A PDF job requires an upload fingerprint")
    reservation = await run_in_threadpool(_admit, owner, path, request_id, size, fingerprint, pdf_job=pdf_job)
    context = _current.set(reservation)
    completed = False
    try:
        yield reservation
        if path == PDF_PATH and fingerprint:
            completed = reservation.pdf_ready
        else:
            completed = path != "/chat" or reservation.chat_saved
    finally:
        _current.reset(context)
        if not reservation.replay:
            await run_in_threadpool(_finish, reservation, completed)


def token_estimate(*parts: str, output_tokens: int = 0) -> int:
    """Allow one token per UTF-8 byte plus framing and the configured output cap."""
    return sum(len(part.encode("utf-8")) + 32 for part in parts) + output_tokens


def _charge(reservation: Reservation, estimated_tokens: int, pdf_batch: int | None,
            model: str | None, embedding_inputs: int | None) -> str:
    with _transaction() as database:
        now = _now(database)
        day = now.date().isoformat()
        changed = database.execute("""
            UPDATE work SET expires_at = %s WHERE owner = %s AND path = %s AND request_id = %s AND lease = %s AND expires_at > %s
        """, (now.timestamp() + LEASE_SECONDS, *reservation.key, reservation.lease, now.timestamp())).rowcount
        if not changed:
            raise PublicError(409, "This study request expired.", code="study_request_expired")
        if pdf_batch is not None:
            if reservation.path != PDF_PATH or pdf_batch < 0:
                raise ValueError("Invalid PDF batch reservation")
            recorded = database.execute("""
                INSERT INTO pdf_batch_attempts (owner, path, request_id, first_chunk)
                VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING
            """, (*reservation.key, pdf_batch)).rowcount
            if not recorded:
                raise PublicError(409, "A PDF batch has an uncertain result and cannot be charged again.",
                                  code="pdf_batch_uncertain")
        _check_usage(database, now, reservation.owner, (0, 1, estimated_tokens, 0), reservation.headers)
        cap = settings.provider_spend_cap_usd_nanos
        if cap is not None:
            cost = reservation_cost(model, embedding_inputs)
            reserved, = database.execute("SELECT COALESCE(SUM(usd_nanos), 0) FROM provider_spend_reservations").fetchone()
            if reserved + cost > cap:
                raise PublicError(429, "The study provider budget has been reached. Saved material is still available.",
                                  code="provider_spend_limit")
            database.execute("""
                INSERT INTO provider_spend_reservations (id, reserved_at, owner, path, request_id, model, usd_nanos)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (str(uuid4()), now, *reservation.key, model, cost))
        _update_usage(database, day, reservation.owner, (0, 1, estimated_tokens, 0))
    return day


def _settle(day: str, owner: str, delta: int) -> None:
    with _transaction() as database:
        _update_usage(database, day, owner, (0, 0, delta, 0))


@asynccontextmanager
async def provider_attempt(estimated_tokens: int, *, pdf_batch: int | None = None,
                           model: str | None = None, embedding_inputs: int | None = None):
    """Debit before sending. Refund the difference only when the provider reports usage."""
    _require_provider_work_enabled()
    reservation = _current.get()
    if reservation is None:
        if settings.provider_spend_cap_usd_nanos is not None:
            raise PublicError(503, "A metered study request is required by the provider budget.",
                              code="provider_reservation_required")
        if pdf_batch is not None:
            raise RuntimeError("PDF batch dispatch requires a reservation")
        # Standalone service callers, including offline provider tests, have no API job.
        yield lambda _actual: None
        return
    if reservation.replay:
        raise _duplicate()
    day = await run_in_threadpool(_charge, reservation, estimated_tokens, pdf_batch, model, embedding_inputs)
    actual = None

    def reported_tokens(tokens: int | None) -> None:
        nonlocal actual
        if type(tokens) is int and tokens > 0:
            actual = tokens

    try:
        yield reported_tokens
    finally:
        if actual is not None and actual != estimated_tokens:
            await run_in_threadpool(_settle, day, reservation.owner, actual - estimated_tokens)
