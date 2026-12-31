from contextlib import asynccontextmanager
from contextvars import ContextVar
from uuid import UUID

import httpx
from fastapi import Request
from fastapi.routing import APIRoute
from postgrest import SyncPostgrestClient
from starlette.types import Receive, Scope, Send

from app.config import settings
from app.errors import PublicError, log_failure

_current: ContextVar[SyncPostgrestClient] = ContextVar("request_database")


class RequestDatabase:
    def table(self, name: str):
        return _current.get().table(name)

    def rpc(self, name: str, params: dict):
        return _current.get().rpc(name, params)


supabase = RequestDatabase()


def unauthorized() -> PublicError:
    return PublicError(401, "Sign in again.", headers={"WWW-Authenticate": "Bearer"})


class AccountRoute(APIRoute):
    async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        async with account(Request(scope)) as owner:
            scope["owner"] = owner
            await super().handle(scope, receive, send)


@asynccontextmanager
async def account(request: Request):
    credentials = request.headers.getlist("authorization")
    if len(credentials) != 1:
        raise unauthorized()
    scheme, _, token = credentials[0].partition(" ")
    if scheme.lower() != "bearer" or not token or not token.isascii() or any(c.isspace() for c in token):
        raise unauthorized()
    base = settings.supabase_url.rstrip("/")
    if not base or not settings.supabase_anon_key:
        raise PublicError(503, "Sign-in is unavailable.")
    headers = {"apikey": settings.supabase_anon_key, "Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(trust_env=not settings.synthetic, timeout=5) as auth:
            response = await auth.get(f"{base}/auth/v1/user", headers=headers)
        if response.status_code in {400, 401, 403, 422}:
            raise unauthorized()
        response.raise_for_status()
        user = response.json()
        if user.get("role") != "authenticated" or user.get("is_anonymous"):
            raise unauthorized()
        owner = str(UUID(user["id"]))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
        log_failure("Session verification", exc)
        raise PublicError(503, "Sign-in is unavailable.") from None

    with httpx.Client(trust_env=not settings.synthetic, headers=headers, timeout=10) as transport:
        db = SyncPostgrestClient(f"{base}/rest/v1", headers=headers, http_client=transport)
        scope = _current.set(db)
        try:
            yield owner
        finally:
            _current.reset(scope)


async def database_ready() -> bool:
    if not settings.supabase_url or not settings.supabase_anon_key:
        return False
    try:
        async with httpx.AsyncClient(trust_env=not settings.synthetic, timeout=2) as client:
            response = await client.post(
                f"{settings.supabase_url.rstrip('/')}/rest/v1/rpc/app_ready",
                headers={"apikey": settings.supabase_anon_key}, json={},
            )
            response.raise_for_status()
            return response.json() is True
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        log_failure("Database readiness check", exc)
        return False
