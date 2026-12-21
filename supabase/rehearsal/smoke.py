"""Local-only pocketprofessor-staging smoke test. Enter through run.py --step3."""

import os
import secrets
from threading import Thread

import smoke_guard


def main():
    smoke_guard.install()
    os.environ.update(
        APP_MODE="synthetic-staging",
        SUPABASE_URL="http://127.0.0.1:55431",
        SUPABASE_ANON_KEY="synthetic",
        FRONTEND_URL="http://127.0.0.1:3001",
        STAGING_PROXY_SECRET=secrets.token_hex(32),
    )
    import smoke_isolation
    import smoke_meter
    from api_check import LOOPBACK, RestProxyServer
    from app.config import settings
    from app.main import app
    from fastapi.testclient import TestClient

    assert settings.synthetic and not settings.gemini_api_key
    proxy = {"X-Study-Proxy": os.environ["STAGING_PROXY_SECRET"]}
    print("pocketprofessor-staging LOCAL ONLY | fixture Auth and Storage | PostgreSQL and PostgREST")
    with RestProxyServer((LOOPBACK, 55431), smoke_isolation.Gateway) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with TestClient(app, raise_server_exceptions=False) as client:
                assert client.get("/ready", headers=proxy).status_code == 200
                a, b = smoke_isolation.setup(client, proxy)
                smoke_isolation.exercise(client, proxy, a, b)
                smoke_meter.exercise(a, b)
                smoke_isolation.finish(client, proxy, a, b)
        finally:
            server.shutdown()
            thread.join()
    smoke_guard.verify()
    print("PASS local Step 3 | no external Python network attempts | hosted checks not run")


if __name__ == "__main__":
    main()
