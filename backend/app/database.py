import asyncio
import logging

import httpx
from supabase import Client, SupabaseException, create_client

from app.config import settings
from app.errors import log_failure

logger = logging.getLogger(__name__)

supabase: Client | None = None
if settings.supabase_url and settings.supabase_service_key:
    try:
        supabase = create_client(settings.supabase_url, settings.supabase_service_key)
    except (SupabaseException, httpx.InvalidURL, ValueError) as exc:
        log_failure("Supabase initialization", exc)
else:
    logger.warning("Supabase configuration is missing")


async def database_ready() -> bool:
    if supabase is None:
        return False
    try:
        async with asyncio.timeout(2), httpx.AsyncClient(timeout=2) as client:
            response = await client.get(
                f"{settings.supabase_url.rstrip('/')}/rest/v1/contents",
                params={"select": "id", "limit": "1"},
                headers={
                    "apikey": settings.supabase_service_key,
                    "Authorization": f"Bearer {settings.supabase_service_key}",
                },
            )
            response.raise_for_status()
            rows = response.json()
            return isinstance(rows, list) and all(isinstance(row, dict) and "id" in row for row in rows)
    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        log_failure("Database readiness check", exc)
        return False
