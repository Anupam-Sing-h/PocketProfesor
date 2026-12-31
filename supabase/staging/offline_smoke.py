"""Drive the managed workflow against disposable offline fixtures only."""

import os
import time
from threading import Thread

import httpx
import smoke_guard
from managed_guard import Budget, Target
from managed_smoke import run


def main():
    smoke_guard.install()
    from api_check import LOOPBACK, RestProxyServer
    from offline_gateway import ADMIN_KEY, Gateway, database

    target = Target("synthetic", os.environ["USAGE_DATABASE_URL"], time.monotonic() + 900)
    with RestProxyServer((LOOPBACK, 55431), Gateway) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:

            def local(key):
                return httpx.Client(
                    base_url="http://127.0.0.1:55431",
                    headers={"apikey": key},
                    trust_env=False,
                    follow_redirects=False,
                    timeout=5,
                )

            with local(target.key) as remote, local(ADMIN_KEY) as admin:
                run(target, remote, admin, Budget(target.deadline), smoke_guard.verify)
        finally:
            server.shutdown()
            thread.join()
    with database() as db:
        for table in ("auth.users", "public.contents", "public.study_versions", "storage.objects"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
        assert db.execute("SELECT requests,tokens FROM study_usage.daily_usage WHERE owner=''").fetchone() == (
            2,
            34,
        )
    assert not Gateway.files and not Gateway.users
    smoke_guard.verify()
    print("PASS offline Step 3B. Zero fixture rows or files. Shared ledger retained 2 calls and 34 tokens.")


if __name__ == "__main__":
    main()
