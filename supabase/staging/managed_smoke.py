"""Step 3B local controller. No hosted traffic without explicit execution gates."""

import base64
import json
import logging
import os
import re
import sys
import time
from contextlib import contextmanager
from functools import partial
from pathlib import Path

import httpx
import psycopg

if __name__ in ("__main__", "__mp_main__"):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from managed_backend import configure_backend, ledger, open_worker
from managed_data import CleanupError, fixtures
from managed_guard import (
    ORIGIN,
    Budget,
    Target,
    authorize,
    client,
    lock_network,
    meter_dsn,
    require,
)
from managed_meter import MeterCheckFailed, exercise_meter, preflight


def expiry(session, now):
    # Auth's /user has already authenticated this exact bearer. Decoding here is
    # only for scheduling local token disposal, never for authorizing a request.
    _, payload, _ = session["bearer"].split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    require(
        claims["iss"] == ORIGIN + "/auth/v1"
        and claims["sub"] == session["owner"]
        and claims["role"] == "authenticated"
        and claims["aud"] == "authenticated"
        and type(claims["exp"]) is int
        and type(claims["iat"]) is int
        and abs(claims["iat"] - now) <= 120
        and claims["exp"] - claims["iat"] == 3600
    )
    return claims["exp"]


def session_headers(token, expires, now):
    return {"Authorization": "Bearer " + token} if now < expires else {}


@contextmanager
def checkpoint(stage):
    """Only fixed labels leave the controller. Driver exceptions can contain secrets."""
    try:
        yield
    except Exception as exc:
        category = "validation"
        if isinstance(exc, psycopg.OperationalError):
            category = "database connection or transport"
        elif isinstance(exc, psycopg.Error):
            category = "database statement"
        elif isinstance(exc, MeterCheckFailed):
            category = "meter invariant"
        elif isinstance(exc, httpx.HTTPError):
            category = "HTTPS transport"
        elif isinstance(exc, PermissionError):
            category = "permission denied"
        print(f"Preflight stopped at {stage} ({category}).", flush=True)
        raise


def run(target, remote, admin, budget, verify):
    with checkpoint("Storage metadata GET"):
        bucket = admin.get("/storage/v1/bucket/materials")
        require(bucket.status_code == 200)
    with checkpoint("Storage bucket settings"):
        metadata = bucket.json()
        require(
            metadata["id"] == metadata["name"] == "materials"
            and metadata["public"] is False
            and metadata["file_size_limit"] == 4194304
            and metadata["allowed_mime_types"] == ["application/pdf"]
        )
    read_ledger = partial(ledger, target)
    with checkpoint("read-only meter preflight"):
        day = preflight(read_ledger)
    with checkpoint("synthetic backend initialization"):
        api, proxy, models = configure_backend(target, budget)
    with api:
        with checkpoint("API readiness"):
            require(api.get("/ready", headers=proxy).status_code == 200)
            verify()

        def check_expired(token):
            require(session_headers(token, expires, expires - 1))
            headers = session_headers(token, expires, expires)
            require(not headers and api.get("/contents", headers={**proxy, **headers}).status_code == 401)
            print("Local expiry boundary returned 401. Natural hosted expiry was not observed.")

        with fixtures(remote, admin, api, proxy, budget.begin_cleanup, check_expired, expiry) as sessions:
            expires = sessions[0]["expires"]
            verify()
            budget.check()
            exercise_meter(partial(open_worker, target), sessions, remote, read_ledger, expected_day=day)
            require(not models.counts())
            verify()
    budget.check()
    verify()


def main():
    logging.disable(logging.CRITICAL)
    if not sys.argv[1:]:
        print("DISARMED. No credentials read or network calls made. See docs/STEP-3B.md.")
        return 0
    try:
        authorize(sys.argv[1:], os.environ, time.time())
        deadline = time.monotonic() + 900
        target = Target(
            os.environ.pop("SUPABASE_STAGING_PUBLISHABLE_KEY"),
            meter_dsn(os.environ.pop("SUPABASE_STAGING_METER_DSN")),
            deadline,
        )
        secret = os.environ.pop("SUPABASE_STAGING_STORAGE_KEY")
        require(re.fullmatch(r"sb_secret_[A-Za-z0-9_-]+", secret))
        # Workers inherit only OS essentials and the controller's synthetic settings.
        for name in list(os.environ):
            if name.upper() not in {"SYSTEMROOT", "WINDIR", "PATH", "TMP", "TEMP", "TMPDIR", "LANG"}:
                del os.environ[name]
        with checkpoint("staging destination and CA"):
            target.validate()
        with checkpoint("HTTPS destination resolution"):
            verify = lock_network()
        budget = Budget(deadline)
        with client(target.key, budget) as remote, client(secret, budget) as admin:
            run(target, remote, admin, budget, verify)
    except CleanupError as problem:
        print("STOP. Cleanup incomplete. Reconcile only this run's staging fixtures before any retry.", problem)
        return 3
    except KeyboardInterrupt:
        print("STOP. Interrupted. Reconcile any recorded fixture IDs after pending writes settle.")
        return 3
    except Exception:  # noqa: BLE001 - never log request bodies, headers or connection errors
        print("STOP. A gate or check failed. Reconcile any recorded fixture IDs after pending writes settle.")
        return 1
    print("INCONCLUSIVE for natural hosted expiry. Other checks and cleanup passed. No automatic retry.")
    return 2


if __name__ == "__main__":
    sys.exit(main())
