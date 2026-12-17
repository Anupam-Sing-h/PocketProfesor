"""Daily usage and work reservations for all processes on one API host."""

import os
import sqlite3
from contextlib import asynccontextmanager, closing, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4

from app.errors import PublicError

LEASE_SECONDS = 900
PROVIDER_TIMEOUT_MS = 60_000
DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "usage.sqlite3"
IMPORT_PATHS = frozenset({"/process-pdf", "/process-video", "/process-video-with-transcript"})
REPLAY_PATHS = frozenset({"/chat", "/generate-flashcards", "/generate-quiz"})
METRICS = ("jobs", "requests", "tokens", "upload_bytes")
LIMITS = {
    "USER": (20, 80, 1_000_000, 64 * 1024**2),
    "GLOBAL": (120, 240, 5_000_000, 256 * 1024**2),
}


def _now() -> datetime:
    return datetime.now(UTC)


def _limit(name: str, default: int) -> int:
    value = int(os.getenv(f"USAGE_{name}", str(default)))
    if value < 1:
        raise ValueError(f"USAGE_{name} must be positive")
    return value


@contextmanager
def _transaction(path: str, *, initialize: bool = False):
    with closing(sqlite3.connect(path, timeout=2)) as database, database:
        database.execute("BEGIN IMMEDIATE")
        if initialize:
            database.execute("""
                CREATE TABLE IF NOT EXISTS work (
                    owner TEXT NOT NULL,
                    path TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    fingerprint TEXT,
                    expires_at REAL NOT NULL,
                    lease TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (owner, path, request_id)
                ) STRICT
            """)
            database.execute("""
                CREATE INDEX IF NOT EXISTS work_active ON work (kind, expires_at, owner)
            """)
            database.execute("""
                CREATE TABLE IF NOT EXISTS daily_usage (
                    day TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    jobs INTEGER NOT NULL,
                    requests INTEGER NOT NULL,
                    tokens INTEGER NOT NULL,
                    upload_bytes INTEGER NOT NULL,
                    PRIMARY KEY (day, owner)
                ) STRICT
            """)
        yield database


def _update_usage(database, day: str, owner: str, counts: tuple[int, int, int, int]) -> None:
    database.executemany("""
        INSERT INTO daily_usage VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (day, owner) DO UPDATE SET
            jobs = jobs + excluded.jobs,
            requests = requests + excluded.requests,
            tokens = tokens + excluded.tokens,
            upload_bytes = upload_bytes + excluded.upload_bytes
    """, [(day, subject, *counts) for subject in (owner, "")])


def _check_usage(
    database, now: datetime, owner: str, counts: tuple[int, int, int, int], headers: dict[str, str]
) -> None:
    reset = datetime.combine(now.date() + timedelta(days=1), time.min, UTC)
    warning = 0
    for subject, scope in ((owner, "USER"), ("", "GLOBAL")):
        current = database.execute("""
            SELECT jobs, requests, tokens, upload_bytes FROM daily_usage WHERE day = ? AND owner = ?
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
    database_path: str
    owner: str
    path: str
    request_id: str
    replay: bool = False
    lease: str = field(default_factory=lambda: uuid4().hex)
    chat_saved: bool = False
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def key(self) -> tuple[str, str, str]:
        return self.owner, self.path, self.request_id


_current: ContextVar[Reservation | None] = ContextVar("usage_reservation", default=None)


def confirm_chat_saved() -> None:
    if reservation := _current.get():
        reservation.chat_saved = True


@asynccontextmanager
async def reserve(owner: str, path: str, request_id: str, size: int, *, fingerprint: str | None = None):
    """Reserve an authenticated ASGI dispatch through its stream or background work."""
    if not owner or not request_id or size < 0 or path not in IMPORT_PATHS | REPLAY_PATHS:
        raise ValueError("Invalid usage reservation")
    reservation = Reservation(os.getenv("USAGE_DB_PATH") or str(DEFAULT_DB_PATH), owner, path, request_id)
    kind = "import" if path in IMPORT_PATHS else "generation"
    with _transaction(reservation.database_path, initialize=True) as database:
        now = _now()
        timestamp = now.timestamp()
        existing = database.execute("""
            SELECT fingerprint, expires_at, completed FROM work WHERE owner = ? AND path = ? AND request_id = ?
        """, reservation.key).fetchone()
        if existing:
            if existing[1] > timestamp or path not in REPLAY_PATHS or not fingerprint or existing[0] != fingerprint:
                raise _duplicate()
            reservation.replay = bool(existing[2])
        if not reservation.replay:
            # Preflight at least one provider request and token. The call's full estimate is
            # reserved when its exact inputs are available.
            upload_bytes = size if path in IMPORT_PATHS else 0
            _check_usage(database, now, owner, (1, 1, 1, upload_bytes), reservation.headers)
            account_active, global_active = database.execute("""
                SELECT COALESCE(SUM(owner = ?), 0), COUNT(*) FROM work WHERE kind = ? AND expires_at > ?
            """, (owner, kind, timestamp)).fetchone()
            if account_active >= 1 or global_active >= _limit(f"GLOBAL_{kind.upper()}_CONCURRENCY", 2):
                raise PublicError(
                    429, "Too many study jobs are running. Try again shortly.",
                    code="study_concurrency_limit", headers={"Retry-After": "1"},
                )
            database.execute(
                """INSERT INTO work VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                   ON CONFLICT (owner, path, request_id) DO UPDATE SET
                       expires_at = excluded.expires_at, lease = excluded.lease""",
                (*reservation.key, kind, fingerprint, timestamp + LEASE_SECONDS, reservation.lease),
            )
            _update_usage(database, now.date().isoformat(), owner, (1, 0, 0, upload_bytes))

    context = _current.set(reservation)
    completed = False
    try:
        yield reservation
        completed = path != "/chat" or reservation.chat_saved
    finally:
        _current.reset(context)
        if not reservation.replay:
            with _transaction(reservation.database_path) as database:
                database.execute(
                    """UPDATE work SET expires_at = 0, completed = ?
                       WHERE owner = ? AND path = ? AND request_id = ? AND lease = ?""",
                    (completed, *reservation.key, reservation.lease),
                )


def token_estimate(*parts: str, output_tokens: int = 0) -> int:
    """Allow one token per UTF-8 byte plus framing and the configured output cap."""
    return sum(len(part.encode("utf-8")) + 32 for part in parts) + output_tokens


@contextmanager
def provider_attempt(estimated_tokens: int):
    """Debit before sending. Refund the difference only when the provider reports usage."""
    reservation = _current.get()
    if reservation is None:
        # Standalone service callers, including offline provider tests, have no API job.
        yield lambda _actual: None
        return
    if reservation.replay:
        raise _duplicate()
    with _transaction(reservation.database_path) as database:
        now = _now()
        day = now.date().isoformat()
        changed = database.execute("""
            UPDATE work SET expires_at = ? WHERE owner = ? AND path = ? AND request_id = ? AND lease = ? AND expires_at > ?
        """, (now.timestamp() + LEASE_SECONDS, *reservation.key, reservation.lease, now.timestamp())).rowcount
        if not changed:
            raise PublicError(409, "This study request expired.", code="study_request_expired")
        _check_usage(database, now, reservation.owner, (0, 1, estimated_tokens, 0), reservation.headers)
        _update_usage(database, day, reservation.owner, (0, 1, estimated_tokens, 0))

    actual = None

    def reported_tokens(tokens: int | None) -> None:
        nonlocal actual
        if type(tokens) is int and tokens > 0:
            actual = tokens

    try:
        yield reported_tokens
    finally:
        if actual is not None and actual != estimated_tokens:
            with _transaction(reservation.database_path) as database:
                _update_usage(database, day, reservation.owner, (0, 0, actual - estimated_tokens, 0))
