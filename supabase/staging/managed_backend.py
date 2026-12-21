"""Local FastAPI test clients. No listening server or deployment."""

import logging
import multiprocessing
import os
import secrets
import sys
import time
from contextlib import contextmanager
from functools import partial
from types import SimpleNamespace

import httpx
import psycopg
from managed_guard import ORIGIN, ROOT, Budget, lock_network, require
from pydantic import SecretStr


@contextmanager
def ledger(target):
    Budget(target.deadline).check()
    with psycopg.connect(target.dsn, connect_timeout=4, prepare_threshold=None) as db:
        db.read_only = True
        db.execute("SET LOCAL statement_timeout = '4s'")
        db.execute("SET LOCAL ROLE study_meter")
        if target.key != "synthetic":
            require(db.pgconn.ssl_in_use and db.info.dbname == "postgres")
        yield db


def configure_backend(target, budget, user_cap=1):
    """Wire only the test process's data adapters. The shipping profile stays loopback-only."""
    logging.disable(logging.CRITICAL)
    require("app.config" not in sys.modules and user_cap in (1, 2))
    for name in list(os.environ):
        if name.startswith("USAGE_"):
            del os.environ[name]
    os.environ.update(
        APP_MODE="synthetic-staging",
        SUPABASE_URL="http://127.0.0.1:55431",
        SUPABASE_ANON_KEY="synthetic",
        FRONTEND_URL="http://127.0.0.1:3001",
        STAGING_PROXY_SECRET=secrets.token_hex(32),
        USAGE_DATABASE_URL="postgresql://api_meter@/pp_stage?host=/work",
        USAGE_USER_DAILY_REQUESTS=str(user_cap),
        USAGE_GLOBAL_DAILY_REQUESTS="2",
    )
    sys.path.insert(0, str(ROOT / "backend"))
    from app import database, usage
    from app.config import settings
    from app.main import app
    from app.services import ai_service, embedding_service
    from app.services.synthetic import synthetic_client
    from fastapi.testclient import TestClient

    require(settings.synthetic and ai_service.client is embedding_service.client is synthetic_client)
    require(not synthetic_client.models.counts())
    if target.key != "synthetic":
        target.validate()
        database.settings = SimpleNamespace(synthetic=True, supabase_url=ORIGIN, supabase_anon_key=target.key)
        database.httpx = SimpleNamespace(
            Client=partial(httpx.Client, event_hooks={"request": [budget.request]}, follow_redirects=False),
            AsyncClient=partial(
                httpx.AsyncClient, event_hooks={"request": [budget.async_request]}, follow_redirects=False
            ),
            HTTPError=httpx.HTTPError,
            InvalidURL=httpx.InvalidURL,
        )
        usage.settings = SimpleNamespace(usage_database_url=SecretStr(target.dsn))
    proxy = {"X-Study-Proxy": settings.staging_proxy_secret.get_secret_value()}
    return TestClient(app, raise_server_exceptions=False), proxy, synthetic_client.models


def serve(pipe, target, cap, verify):
    budget = Budget(target.deadline)
    budget.remaining = 36
    client, proxy, models = configure_backend(target, budget, cap)
    with client:
        pipe.send(("ready", models.counts()))
        while pipe.poll(60):
            message = pipe.recv()
            if message is None:
                break
            budget.check()
            bearer, body = message
            response = client.post("/generate-quiz", headers={**proxy, "Authorization": bearer}, json=body)
            verify()
            pipe.send((response.status_code, response.json(), models.counts()))
    verify()


def worker(pipe, target, cap):
    try:
        if target.key == "synthetic":
            import smoke_guard

            smoke_guard.install()
            verify = smoke_guard.verify
        else:
            target.validate()
            verify = lock_network()
        serve(pipe, target, cap, verify)
    except BaseException:  # noqa: BLE001 - redact all worker failures at the process boundary
        # Do not serialize tracebacks, URLs or credentials to the parent.
        sys.exit(1)
    finally:
        pipe.close()


class QuizClient:
    def __init__(self, pipe, deadline):
        self.pipe = pipe
        self.deadline = deadline
        ready, self.calls = self.receive()
        require(ready == "ready")

    def receive(self):
        timeout = min(75, self.deadline - time.monotonic() - 180)
        require(timeout > 0 and self.pipe.poll(timeout))
        return self.pipe.recv()

    def counts(self):
        return self.calls

    def post(self, path, *, headers, json):
        require(path == "/generate-quiz" and set(headers) == {"Authorization"})
        self.pipe.send((headers["Authorization"], json))
        status, result, self.calls = self.receive()
        return httpx.Response(status, json=result)


@contextmanager
def open_worker(target, user_cap, global_cap):
    require(global_cap == 2 and user_cap in (1, 2))
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    process = ctx.Process(target=worker, args=(child, target, user_cap))
    with parent, child:
        process.start()
        child.close()
        try:
            client = QuizClient(parent, target.deadline)
            yield client, client
            parent.send(None)
            process.join(10)
            require(process.exitcode == 0)
        finally:
            if process.is_alive():
                process.terminate()
                process.join(5)
            process.close()
