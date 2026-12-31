"""Run with pytest --disable-socket. No project credentials or live endpoints."""

import base64
import hashlib
import json
import socket
import sys
import time

import httpx
import managed_guard as guard
import managed_smoke
import psycopg
import pytest
from managed_smoke import expiry, session_headers
from psycopg.conninfo import conninfo_attempts, conninfo_to_dict

DSN = f"postgresql://api_meter.{guard.REF}:fixture@{guard.POOL}:5432/postgres?sslmode=verify-full"
NOW = 1700000000


def test_guarded_psycopg_resolution(monkeypatch):
    """Drive the pinned driver's resolver with an in-memory DNS answer and no socket."""
    hooks = []

    def resolve(host, port, family=0, type=0, proto=0, flags=0):
        for hook in hooks:
            hook("socket.getaddrinfo", (host, port, family, type, proto))
        ip = "1.1.1.1" if host == guard.HOST else "192.0.2.1"
        return [(socket.AF_INET, type, proto, "", (ip, int(port)))]

    monkeypatch.setattr(sys, "addaudithook", hooks.append)
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    verify = guard.lock_network()
    attempts = conninfo_attempts(conninfo_to_dict(DSN))
    assert [item["hostaddr"] for item in attempts] == ["192.0.2.1"]
    verify()
    (audit,) = hooks
    for host, port, kind, proto in (
        (guard.POOL + ".invalid", "5432", socket.SOCK_STREAM, socket.IPPROTO_TCP),
        (guard.POOL, "6543", socket.SOCK_STREAM, socket.IPPROTO_TCP),
        (guard.POOL, "5432", socket.SOCK_DGRAM, socket.IPPROTO_UDP),
    ):
        with pytest.raises(PermissionError):
            resolve(host, port, type=kind, proto=proto)
    for event, args in (
        ("socket.gethostbyname", (guard.POOL,)),
        ("socket.connect", (None, ("192.0.2.1", 5432))),
        ("socket.connect", (None, ("192.0.2.1", 443))),
        ("socket.sendto", (None, ("192.0.2.1", 5432))),
    ):
        with pytest.raises(PermissionError):
            audit(event, args)
    with pytest.raises(RuntimeError):
        verify()


@pytest.mark.parametrize("failure", ["storage", "meter"])
def test_preflight_reports_stage_without_sensitive_values(monkeypatch, capsys, failure):
    sentinel = "sensitive-fixture-never-print"

    def metadata(request):
        assert request.url.path == "/storage/v1/bucket/materials"
        if failure == "storage":
            raise httpx.ConnectError(sentinel)
        return httpx.Response(
            200,
            json={
                "id": "materials",
                "name": "materials",
                "public": False,
                "file_size_limit": 4194304,
                "allowed_mime_types": ["application/pdf"],
            },
        )

    def connect(*args, **kwargs):
        raise psycopg.OperationalError(sentinel)

    monkeypatch.setattr(psycopg, "connect", connect)
    target = guard.Target("sb_publishable_fixture", DSN, time.monotonic() + 899)
    expected = httpx.ConnectError if failure == "storage" else psycopg.OperationalError
    with (
        httpx.Client(base_url=guard.ORIGIN, transport=httpx.MockTransport(metadata)) as admin,
        pytest.raises(expected),
    ):
        managed_smoke.run(target, None, admin, guard.Budget(target.deadline), None)
    out, err = capsys.readouterr()
    stage = (
        "Storage metadata GET (HTTPS transport)"
        if failure == "storage"
        else ("read-only meter preflight (database connection or transport)")
    )
    assert stage in out
    assert sentinel not in out + err and DSN not in out + err


def receipt():
    return {
        "checked_at": NOW,
        "ref": guard.REF,
        "plan": "free",
        "pooler": guard.POOL,
        "jwt_seconds": 3600,
        "migrations": ["20261218000000", "20261220000000", "20261221201123", "20261226145500", "20261227143000"],
        "free_capacity_with_cleanup": True,
        "no_billable_overages": True,
        "exclusive_window": True,
        "signup_disabled": True,
        "anonymous_disabled": True,
        "private_schemas_hidden": True,
        "owner_policies_verified": True,
        "direct_material_reads_disabled": True,
        "no_external_hooks": True,
    }


def test_gate():
    guard.check_receipt(receipt(), NOW)
    for k in receipt():
        with pytest.raises(RuntimeError):
            guard.check_receipt({**receipt(), k: False}, NOW)
    with pytest.raises(RuntimeError):
        guard.check_receipt({**receipt(), "migrations": receipt()["migrations"][:-1]}, NOW)
    for now in (NOW - 1, NOW + 301, 86300):
        with pytest.raises(RuntimeError):
            guard.check_receipt({**receipt(), "checked_at": min(NOW, now) if now == 86300 else NOW}, now)


def test_pinned_uri(tmp_path, monkeypatch):
    ca = tmp_path / "fixture ca.crt"
    ca.write_bytes(b"fixture")
    monkeypatch.setattr(guard, "CA", ca)
    monkeypatch.setattr(guard, "CA_HASH", hashlib.sha256(b"fixture").hexdigest())
    dsn = guard.meter_dsn(DSN)
    target = guard.Target("sb_publishable_fixture", dsn, time.monotonic() + 899)
    target.validate()
    assert conninfo_to_dict(dsn)["sslrootcert"] == str(ca)
    assert "fixture" not in repr(target)
    for value in (
        DSN.replace(guard.POOL, "other.invalid"),
        DSN.replace(guard.REF, "other"),
        DSN.replace("api_meter", "postgres"),
        DSN.replace("verify-full", "require"),
        DSN.replace("5432", "6543"),
        DSN + "&hostaddr=127.0.0.1",
        DSN + "&service=foreign",
    ):
        with pytest.raises(RuntimeError):
            guard.meter_dsn(value)
    ca.write_bytes(b"changed")
    with pytest.raises(RuntimeError):
        target.validate()


def test_exact_origin_and_cleanup_reserve():
    budget = guard.Budget(time.monotonic() + 890)
    with guard.client("synthetic", budget) as client:
        assert not client.follow_redirects and not client.trust_env
        req = client.build_request("GET", "/auth/v1/user")
        budget.request(req)
        for base in (
            "http://" + guard.HOST,
            guard.ORIGIN + ".invalid",
            guard.ORIGIN + ":8443",
            "https://user@" + guard.HOST,
        ):
            with pytest.raises(RuntimeError):
                budget.request(httpx.Request("GET", base + "/auth/v1/user"))
        with pytest.raises(RuntimeError):
            budget.request(client.build_request("POST", "/functions/v1/anything"))
        budget.deadline = time.monotonic() + 150
        with pytest.raises(RuntimeError):
            budget.request(req)
        budget.begin_cleanup()
        budget.request(req)
        budget.deadline = time.monotonic() - 1
        with pytest.raises(RuntimeError):
            budget.request(req)


def test_expiry_for_already_authenticated_session():
    def session(issuer):
        body = json.dumps(
            {
                "sub": "A",
                "role": "authenticated",
                "aud": "authenticated",
                "iss": issuer,
                "exp": NOW + 3600,
                "iat": NOW,
            }
        ).encode()
        return {"owner": "A", "bearer": "test." + base64.urlsafe_b64encode(body).decode() + ".fixture"}

    valid = session(guard.ORIGIN + "/auth/v1")
    end = expiry(valid, NOW)
    assert session_headers(valid["bearer"], end, end - 1)
    assert not session_headers(valid["bearer"], end, end)
    with pytest.raises(RuntimeError):
        expiry(session("https://other.invalid/auth/v1"), NOW)
    with pytest.raises(RuntimeError):
        expiry(valid, end - 60)


def test_managed_http_clients_use_only_pinned_transport(monkeypatch, tmp_path):
    """Check the real FastAPI wiring with HTTPX transports replaced before app import."""
    import logging
    import os
    import sys
    from unittest.mock import patch

    from managed_backend import configure_backend

    ca = tmp_path / "fixture.crt"
    ca.write_bytes(b"fixture")
    monkeypatch.setattr(guard, "CA", ca)
    monkeypatch.setattr(guard, "CA_HASH", hashlib.sha256(b"fixture").hexdigest())
    target = guard.Target("sb_publishable_fixture", guard.meter_dsn(DSN), time.monotonic() + 899)
    budget = guard.Budget(target.deadline)
    seen = []

    async def auth(_transport, request):
        seen.append(request)
        return httpx.Response(200, json={"role": "authenticated", "id": "10000000-0000-4000-8000-000000000001"})

    def rest(_transport, request):
        seen.append(request)
        return httpx.Response(200, json=[])

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", auth)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", rest)
    monkeypatch.chdir(tmp_path)
    before = logging.root.manager.disable
    monkeypatch.setattr(sys, "path", sys.path.copy())
    try:
        with (
            patch.dict(
                os.environ,
                {key: os.environ[key] for key in ("SystemRoot", "PATH", "TEMP", "TMP") if key in os.environ},
                clear=True,
            ),
            patch.dict(sys.modules),
        ):
            api, proxy, models = configure_backend(target, budget)
            with api:
                response = api.get("/contents", headers={**proxy, "Authorization": "Bearer fixture"})
            assert response.status_code == 200 and response.json() == {"contents": []}
            assert [r.url.path for r in seen] == ["/auth/v1/user", "/rest/v1/contents"]
            assert all(r.url.host == guard.HOST and r.url.scheme == "https" for r in seen)
            assert all(r.headers["apikey"] == target.key and "x-study-proxy" not in r.headers for r in seen)
            assert not models.counts() and budget.remaining == 218
    finally:
        logging.disable(before)
