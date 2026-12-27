"""Offline checks for fixture cleanup when hosted responses are ambiguous."""

import json
from uuid import uuid4

import httpx
import managed_data as data
import pytest

ORIGIN = "https://staging.example.invalid"
ADMIN = {"apikey": "synthetic-admin"}
PUBLIC = {"apikey": "synthetic-public"}


def client(handler, headers):
    return httpx.Client(base_url=ORIGIN, transport=httpx.MockTransport(handler), headers=headers, trust_env=False)


@pytest.mark.parametrize("failure", ["timeout", "gateway"])
def test_auth_cleanup_recovers_user_after_lost_creation_response(failure):
    owner = str(uuid4())
    fixture = None
    deleted = []
    cleanup_started = []

    def transport(request):
        nonlocal fixture
        assert request.headers["apikey"] == ADMIN["apikey"]
        assert "Authorization" not in request.headers
        location = request.url.path
        if location == data.LIST:
            return httpx.Response(200, json=[])
        if location == data.USERS and request.method == "GET":
            return httpx.Response(200, json={"users": [fixture] if fixture else []})
        if location == data.USERS and request.method == "POST":
            body = json.loads(request.content)
            assert body["email_confirm"] and body["email"].endswith("@example.invalid")
            fixture = {"id": owner, "email": body["email"]}
            if failure == "gateway":
                return httpx.Response(504)
            raise httpx.ReadTimeout("simulated lost creation response", request=request)
        assert location == f"{data.USERS}/{owner}"
        assert cleanup_started
        if request.method == "DELETE":
            assert json.loads(request.content) == {"should_soft_delete": False}
            deleted.append(fixture["id"])
            fixture = None
            return httpx.Response(200, json={})
        return httpx.Response(200, json=fixture) if fixture else httpx.Response(404)

    with (
        client(transport, PUBLIC) as remote,
        client(transport, ADMIN) as admin,
        pytest.raises(data.CleanupError, match="Network outcome uncertain"),
        data.fixtures(remote, admin, None, {}, lambda: cleanup_started.append(True), None, None),
    ):
        pytest.fail("fixture setup should fail")
    assert deleted == [owner]
    assert fixture is None
    assert cleanup_started == [True]


def test_cleanup_removes_only_exact_storage_keys_and_keeps_unrelated_auth_user():
    fixture = {
        "owner": str(uuid4()),
        "content": str(uuid4()),
        "email": "fixture@example.invalid",
        "creation_attempted": True,
    }
    unrelated_user = {"id": str(uuid4()), "email": "other@example.invalid"}
    users = [{"id": fixture["owner"], "email": fixture["email"]}, unrelated_user]
    expected = {data.path(fixture), data.path(fixture, "extra.pdf")}
    unrelated_file = f"{unrelated_user['id']}/{uuid4()}/lesson.pdf"
    stored = {*expected, unrelated_file}

    def transport(request):
        path = request.url.path
        if request.method == "DELETE" and path == f"{data.OBJECT}/{data.BUCKET}":
            deleted = set(json.loads(request.content)["prefixes"])
            assert deleted == expected
            stored.difference_update(deleted)
            return httpx.Response(200, json=[])
        if path.startswith(f"{data.OBJECT}/{data.BUCKET}/"):
            assert all(not path.endswith(name) for name in stored)
            return httpx.Response(400, json={"statusCode": "404", "message": "Object not found"})
        if path == data.LIST:
            return httpx.Response(200, json=[{"name": name} for name in sorted(stored)])
        if path == data.USERS:
            return httpx.Response(200, json={"users": users})
        assert path == f"{data.USERS}/{fixture['owner']}"
        if request.method == "DELETE":
            users.pop(0)
            return httpx.Response(200, json={})
        return httpx.Response(200, json=users[0]) if len(users) == 2 else httpx.Response(404)

    with (
        client(transport, PUBLIC) as remote,
        client(transport, ADMIN) as admin,
        pytest.raises(data.CleanupError, match="Auth inventory readback, Storage inventory"),
    ):
        data.cleanup(remote, admin, [fixture])
    assert users == [unrelated_user]
    assert stored == {unrelated_file}


@pytest.mark.parametrize("failure", ["timeout", "gateway"])
@pytest.mark.parametrize("delete_committed", [True, False])
def test_cleanup_reads_owner_row_after_lost_delete_response(failure, delete_committed):
    fixture = {
        "owner": str(uuid4()),
        "content": str(uuid4()),
        "email": "fixture@example.invalid",
        "cleanup_bearer": "synthetic-owner",
    }
    user = {"id": fixture["owner"], "email": fixture["email"]}
    row = {"id": fixture["content"], "owner_id": fixture["owner"]}
    row_requests = []

    def transport(request):
        nonlocal row, user
        route = request.url.path
        if route == data.CONTENTS:
            assert request.headers["apikey"] == PUBLIC["apikey"]
            assert request.headers["Authorization"] == "Bearer synthetic-owner"
            assert dict(request.url.params) == data.query(fixture["content"], fixture["owner"])
            row_requests.append(request.method)
            if request.method == "DELETE":
                if delete_committed:
                    row = None
                if failure == "timeout":
                    raise httpx.ReadTimeout("simulated lost delete response", request=request)
                return httpx.Response(504)
            assert request.method == "GET"
            return httpx.Response(200, json=[row] if row else [])
        assert request.headers["apikey"] == ADMIN["apikey"]
        assert "Authorization" not in request.headers
        if route == data.LIST or route == f"{data.OBJECT}/{data.BUCKET}":
            return httpx.Response(200, json=[])
        if route.startswith(f"{data.OBJECT}/{data.BUCKET}/"):
            return httpx.Response(400, json={"statusCode": "404"})
        if route == data.USERS:
            return httpx.Response(200, json={"users": [user] if user else []})
        assert route == f"{data.USERS}/{fixture['owner']}"
        if request.method == "DELETE":
            user = None
            return httpx.Response(200, json={})
        return httpx.Response(200, json=user) if user else httpx.Response(404)

    with client(transport, PUBLIC) as remote, client(transport, ADMIN) as admin:
        if delete_committed:
            data.cleanup(remote, admin, [fixture])
        else:
            with pytest.raises(data.CleanupError, match="Owner fixture cleanup"):
                data.cleanup(remote, admin, [fixture])

    assert row_requests == ["DELETE", "GET"]
    assert (row is None) == delete_committed
    assert user is None
    assert "cleanup_bearer" not in fixture
