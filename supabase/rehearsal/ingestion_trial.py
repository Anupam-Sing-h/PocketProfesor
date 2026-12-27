"""Drive PDF recovery through FastAPI and the isolated PostgreSQL ledger."""

import os
import secrets
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from uuid import UUID, uuid4

import fitz

OWNERS = {
    "partial": "10000000-0000-4000-8000-000000000001",
    "complete": "10000000-0000-4000-8000-000000000002",
    "admission": "10000000-0000-4000-8000-000000000003",
    "takeover": "10000000-0000-4000-8000-000000000004",
    "uncertain": "10000000-0000-4000-8000-000000000005",
}
STOP_AFTER_BATCH = 73
STOP_IN_ADMISSION = 74
STOP_AFTER_DISPATCH = 75
EMBEDDINGS = Path("ingestion-embedding-calls")
PUBLISH_PAUSED = Path("ingestion-publish-paused")
RELEASE_STALE = Path("ingestion-release-stale")
WORKER_TIMEOUT = 35


def sql(statement):
    assert os.environ.get("PGHOST") == "/work" and os.environ.get("PGDATABASE") == "pp_stage"
    return subprocess.check_output(
        ["psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-c", statement], text=True, timeout=5,
    ).strip()


def wait_for_file(path, timeout=20):
    deadline = time.monotonic() + timeout
    while not path.is_file():
        assert time.monotonic() < deadline, f"Timed out waiting for {path.name}"
        time.sleep(0.05)


@contextmanager
def gateway_for(phase, factory):
    if phase in {"active", "takeover"}:
        # The paused worker owns the loopback gateway while a second process runs.
        yield
        return
    with factory() as gateway:
        thread = Thread(target=gateway.serve_forever)
        thread.start()
        try:
            yield
        finally:
            gateway.shutdown()
            thread.join()


def upload(filename="trial.pdf"):
    return {"file": (filename, Path("trial.pdf").read_bytes(), "application/pdf")}


def post_pdf(api, access, filename="trial.pdf"):
    return api.post("/process-pdf", headers=access, files=upload(filename))


def assert_resume(api, access, peer_access, expected_id):
    if expected_id:
        assert post_pdf(api, access, "other.pdf").status_code == 409
    lesson = post_pdf(api, access).raise_for_status().json()
    lesson_id = str(UUID(lesson["content_id"]))
    assert not expected_id or lesson_id == expected_id
    route = f"/contents/{lesson_id}"
    assert api.get(route, headers=access).raise_for_status().json()["status"] == "ready"
    assert api.get(route, headers=peer_access).status_code == 404
    replay = post_pdf(api, access).raise_for_status().json()
    assert replay["status"] == "ready" and replay["content_id"] == lesson_id


def expect_checkpoint_error(checkpoint, code, reservation, action, payload=None):
    from app.errors import PublicError

    try:
        checkpoint(reservation, action, payload)
    except PublicError as error:
        assert error.status_code == 409 and error.code == code
    else:
        raise AssertionError(f"{action} accepted when {code} was expected")


def worker(phase, request_id, scenario, expected_id=""):
    from accounts import Gateway, headers
    from api_check import LOOPBACK, RestProxyServer
    from fastapi.testclient import TestClient

    owner = OWNERS[scenario]
    os.environ.update(
        APP_MODE="synthetic-staging", SUPABASE_URL=f"http://{LOOPBACK}:55431", SUPABASE_ANON_KEY="synthetic",
        FRONTEND_URL="http://127.0.0.1:3001", STAGING_PROXY_SECRET=secrets.token_hex(32),
        USAGE_USER_DAILY_REQUESTS="2" if scenario == "partial" else "1", USAGE_GLOBAL_DAILY_REQUESTS="6",
    )
    from app import usage
    from app.main import app
    from app.services import embedding_service, pdf_ingestion

    access = {**headers(owner), "X-Study-Proxy": os.environ["STAGING_PROXY_SECRET"], "Idempotency-Key": request_id}
    peer = next(candidate for candidate in OWNERS.values() if candidate != owner)
    peer_access = {**access, **headers(peer)}
    embed = embedding_service.client.models.embed_content
    checkpoint = usage._pdf_checkpoint
    open_pdf_import = usage._open_pdf_import
    committed_batch = None
    publication_ack_lost = False

    def count_embedding(**kwargs):
        with EMBEDDINGS.open("a", encoding="utf-8") as calls:
            calls.write(f"{scenario}\n")
        result = embed(**kwargs)
        if phase == "uncertain-first":
            os._exit(STOP_AFTER_DISPATCH)
        return result

    def interrupt_admission(database, reservation, fingerprint, *, create):
        assert create
        job = open_pdf_import(database, reservation, fingerprint, create=create)
        assert job["content_id"] and job["status"] == "processing"
        os._exit(STOP_IN_ADMISSION)

    def controlled_checkpoint(reservation, action, payload=None):
        nonlocal committed_batch, publication_ack_lost
        if phase == "stale" and action == "publish":
            assert committed_batch is not None
            PUBLISH_PAUSED.touch()
            wait_for_file(RELEASE_STALE, timeout=2 * WORKER_TIMEOUT + 15)
            late_metadata = {"title": "Stale title", "raw_text": "Stale text", "page_count": 2}
            for operation, data in (
                ("batch", committed_batch), ("metadata", late_metadata), ("publish", payload), ("fail", None),
            ):
                expect_checkpoint_error(checkpoint, "pdf_lease_lost", reservation, operation, data)
            print("Expired worker was denied batch, metadata, publish and failure writes.")
            return checkpoint(reservation, action, payload)

        result = checkpoint(reservation, action, payload)
        if phase == "takeover" and action == "publish":
            assert not publication_ack_lost
            publication_ack_lost = True
            raise RuntimeError("Synthetic loss of the committed publication acknowledgement")
        if action == "batch":
            committed_batch = payload
            if phase == "checkpoint-first":
                assert len(payload["chunks"]) == (1 if scenario == "partial" else 2)
                if scenario == "partial":
                    expect_checkpoint_error(checkpoint, "pdf_checkpoint_conflict", reservation,
                                            "publish", {"chunk_count": 2})
                os._exit(STOP_AFTER_BATCH)
        return result

    with (
        gateway_for(phase, lambda: RestProxyServer((LOOPBACK, 55431), Gateway)),
        TestClient(app, raise_server_exceptions=False) as api,
        patch.object(embedding_service.client.models, "embed_content", count_embedding),
        patch.object(pdf_ingestion, "BATCH_SIZE", 1 if scenario == "partial" else 20),
        patch.object(usage, "_pdf_checkpoint", controlled_checkpoint),
    ):
        assert api.get("/ready", headers=access).status_code == 200
        if phase == "admission-first":
            with patch.object(usage, "_open_pdf_import", interrupt_admission):
                post_pdf(api, access)
            raise AssertionError("The worker did not stop inside admission")
        if phase in {"checkpoint-first", "uncertain-first"}:
            post_pdf(api, access)
            raise AssertionError("The worker did not stop at the requested checkpoint")
        if phase == "stale":
            reply = post_pdf(api, access).raise_for_status().json()
            assert reply["status"] == "processing"
            assert api.get(f"/contents/{reply['content_id']}", headers=access).json()["status"] == "ready"
            return
        if phase == "active":
            assert post_pdf(api, access).status_code == 409
            return
        if phase == "uncertain-retry":
            for _ in range(2):
                assert post_pdf(api, access).raise_for_status().json()["content_id"] == expected_id
                route = f"/contents/{expected_id}"
                assert api.get(route, headers=access).raise_for_status().json()["status"] == "error"
            return
        if phase == "delete":
            api.delete(f"/contents/{expected_id}", headers=access).raise_for_status()
            assert post_pdf(api, access).status_code == 404
            assert api.get(f"/contents/{expected_id}", headers=access).status_code == 404
            return
        assert phase in {"retry", "takeover"}
        assert_resume(api, access, peer_access, expected_id)
        if phase == "takeover":
            assert publication_ack_lost
            print("Publication stayed complete after a simulated lost acknowledgement.")


def readback(owner):
    assert owner in OWNERS.values()
    return (
        sql(f"SELECT string_agg(status, ',') FROM public.contents WHERE owner_id = '{owner}'"),
        sql(f"SELECT string_agg(chunk_index::text, ',' ORDER BY chunk_index) FROM public.chunks WHERE owner_id = '{owner}'"),
        sql(f"SELECT count(*) FROM public.ingestion_jobs WHERE owner_id = '{owner}'"),
        sql(f"SELECT completed FROM study_usage.work WHERE kind='import' AND owner = '{owner}'"),
        sql(f"SELECT concat_ws('|', jobs, requests, tokens, upload_bytes) FROM study_usage.daily_usage WHERE owner = '{owner}'"),
        sql(f"SELECT string_agg(first_chunk::text, ',' ORDER BY first_chunk) FROM study_usage.pdf_batch_attempts WHERE owner = '{owner}'"),
    )


def lesson_id(owner):
    assert owner in OWNERS.values()
    return str(UUID(sql(f"SELECT id FROM public.contents WHERE owner_id = '{owner}'")))


def lesson_and_meter(owner):
    assert owner in OWNERS.values()
    return sql(f"""SELECT jsonb_build_object(
                   'lesson', to_jsonb(c),
                   'chunks', (SELECT jsonb_agg(to_jsonb(ch) ORDER BY chunk_index) FROM public.chunks ch
                              WHERE ch.owner_id = c.owner_id AND ch.content_id = c.id),
                   'work', (SELECT jsonb_agg(to_jsonb(w) ORDER BY w.request_id) FROM study_usage.work w
                            WHERE w.owner = '{owner}'),
                   'daily', (SELECT jsonb_agg(to_jsonb(d) ORDER BY d.owner, d.day) FROM study_usage.daily_usage d
                             WHERE d.owner IN ('{owner}', '')),
                   'batch_attempts', (SELECT jsonb_agg(to_jsonb(a) ORDER BY a.request_id, a.first_chunk)
                                      FROM study_usage.pdf_batch_attempts a WHERE a.owner = '{owner}'))
                  FROM public.contents c WHERE c.owner_id = '{owner}'""")


def expire_lease(owner, request_id):
    # The entire database is disposable. Move only this synthetic active lease past
    # PostgreSQL's clock to exercise the normal takeover predicate without sleeping.
    assert owner in OWNERS.values() and str(UUID(request_id)) == request_id
    assert sql(f"""UPDATE study_usage.work SET expires_at = extract(epoch FROM clock_timestamp()) - 1
                    WHERE owner = '{owner}' AND path = '/process-pdf' AND request_id = '{request_id}'
                      AND NOT completed AND expires_at > extract(epoch FROM clock_timestamp())
                    RETURNING request_id""") == request_id


def await_database_condition(database, statement, parameters, label, timeout=8):
    deadline = time.monotonic() + timeout
    while database.execute(statement, parameters).fetchone() != (True,):
        assert time.monotonic() < deadline, f"Timed out waiting for {label}"
        time.sleep(0.05)


def prove_lease_expires_during_lock(owner, request_id):
    import psycopg
    from psycopg.types.json import Jsonb

    assert owner == OWNERS["takeover"] and str(UUID(request_id)) == request_id
    assert os.environ.get("PGHOST") == "/work" and os.environ.get("PGDATABASE") == "pp_stage"
    target = "dbname=pp_stage host=/work"
    application_name = "pdf-lock-wait-fixture"

    def delayed_write(lease):
        with psycopg.connect(target, user="api_meter", application_name=application_name) as database:
            database.execute("SET LOCAL ROLE study_meter")
            database.execute("SET LOCAL lock_timeout = '12s'")
            return database.execute(
                "SELECT study_usage.write_pdf_checkpoint(%s, %s, %s, 'metadata', %s)",
                (owner, request_id, lease, Jsonb({"title": "Late edit", "raw_text": "Late text", "page_count": 2})),
            ).fetchone()

    with (
        psycopg.connect(target, user="postgres") as holder,
        psycopg.connect(target, user="postgres", autocommit=True) as observer,
        ThreadPoolExecutor(max_workers=1) as threads,
    ):
        holder.execute("SELECT id FROM public.contents WHERE owner_id = %s FOR UPDATE", (owner,))
        lease, = observer.execute(
            """UPDATE study_usage.work SET expires_at = extract(epoch FROM clock_timestamp()) + 5
               WHERE owner = %s AND path = '/process-pdf' AND request_id = %s
                   AND NOT completed AND expires_at > extract(epoch FROM clock_timestamp())
               RETURNING lease""", (owner, request_id),
        ).fetchone()
        snapshot = lesson_and_meter(owner)
        checkpoint = threads.submit(delayed_write, lease)
        try:
            await_database_condition(
                observer,
                """SELECT %s = ANY(pg_blocking_pids(pid)) FROM pg_stat_activity WHERE application_name = %s""",
                (holder.info.backend_pid, application_name), "the checkpoint to block on the lesson row", timeout=4,
            )
            await_database_condition(
                observer,
                """SELECT expires_at <= extract(epoch FROM clock_timestamp()) FROM study_usage.work
                   WHERE owner = %s AND path = '/process-pdf' AND request_id = %s""",
                (owner, request_id), "the synthetic lease to expire",
            )
        finally:
            holder.rollback()
        assert checkpoint.result(timeout=5) == ("lease_lost",)
        assert lesson_and_meter(owner) == snapshot
    print("A checkpoint that waited on a locked lesson lost its lease before the lock was released.")


def run_worker(phase, request_id, scenario, expected_id="", *, expected_exit=0):
    result = subprocess.run(
        [sys.executable, "-Bu", __file__, phase, request_id, scenario, expected_id],
        timeout=WORKER_TIMEOUT, check=False,
    )
    assert result.returncode == expected_exit, f"{scenario}/{phase}: exited with {result.returncode}"


def prove_admission(size):
    owner = OWNERS["admission"]
    request_id = str(uuid4())
    run_worker("admission-first", request_id, "admission", expected_exit=STOP_IN_ADMISSION)
    assert readback(owner) == ("", "", "0", "", "", "")
    run_worker("retry", request_id, "admission")
    assert readback(owner) == ("ready", "0,1", "1", "t", f"1|1|8|{size}", "0")
    run_worker("delete", request_id, "admission", lesson_id(owner))
    assert readback(owner) == ("", "", "0", "t", f"1|1|8|{size}", "0")
    print("Admission rolled back on worker exit. Exact retry made one lesson and one debit. Deletion stayed final.")


def prove_checkpoints(size):
    trials = (("partial", "0", 4, 2, "0,1"), ("complete", "0,1", 8, 1, "0"))
    for scenario, interrupted_chunks, interrupted_tokens, requests, attempts in trials:
        owner = OWNERS[scenario]
        request_id = str(uuid4())
        run_worker("checkpoint-first", request_id, scenario, expected_exit=STOP_AFTER_BATCH)
        assert readback(owner) == ("processing", interrupted_chunks, "1", "f", f"1|1|{interrupted_tokens}|{size}", "0")
        expire_lease(owner, request_id)
        run_worker("retry", request_id, scenario, lesson_id(owner))
        assert readback(owner) == ("ready", "0,1", "1", "t", f"1|{requests}|8|{size}", attempts)
    print("Both saved checkpoints resumed to two unique chunks per lesson and three debits total.")


def prove_takeover(size):
    owner = OWNERS["takeover"]
    request_id = str(uuid4())
    process = subprocess.Popen([sys.executable, "-Bu", __file__, "stale", request_id, "takeover"])
    try:
        wait_for_file(PUBLISH_PAUSED, timeout=WORKER_TIMEOUT)
        content_id = lesson_id(owner)
        assert readback(owner) == ("processing", "0,1", "1", "f", f"1|1|8|{size}", "0")
        run_worker("active", request_id, "takeover")
        prove_lease_expires_during_lock(owner, request_id)
        run_worker("takeover", request_id, "takeover", content_id)
        assert process.poll() is None
        assert readback(owner) == ("ready", "0,1", "1", "t", f"1|1|8|{size}", "0")
        snapshot = lesson_and_meter(owner)
        assert snapshot
        RELEASE_STALE.touch()
        assert process.wait(timeout=12) == 0
        assert lesson_id(owner) == content_id
        assert readback(owner) == ("ready", "0,1", "1", "t", f"1|1|8|{size}", "0")
        assert lesson_and_meter(owner) == snapshot
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
    print("Replacement published the original lesson. The stale worker changed no lesson, chunk or meter rows.")


def prove_uncertain_debit(size):
    owner = OWNERS["uncertain"]
    request_id = str(uuid4())
    run_worker("uncertain-first", request_id, "uncertain", expected_exit=STOP_AFTER_DISPATCH)
    before = readback(owner)
    assert before[:4] == ("processing", "", "1", "f") and before[5] == "0"
    jobs, requests, estimate, charged_size = map(int, before[4].split("|"))
    assert (jobs, requests, charged_size) == (1, 1, size) and estimate > 8
    expire_lease(owner, request_id)
    run_worker("uncertain-retry", request_id, "uncertain", lesson_id(owner))
    assert readback(owner) == ("error", *before[1:])
    print("An uncertain provider outcome kept its original debit. Exact retries sent no new provider calls.")
    return estimate


def run():
    assert sql("""SELECT NOT has_function_privilege('authenticated', 'public.start_pdf_ingestion(uuid,text)', 'EXECUTE')
                  AND NOT has_function_privilege('authenticated', 'public.publish_pdf_ingestion(uuid,integer)', 'EXECUTE')""") == "t"
    with fitz.open() as document:
        for line in ("Synthetic content about vertical axes.", "Synthetic content about horizontal axes."):
            document.new_page().insert_text((54, 54), line)
        document.save("trial.pdf")
    for owner in OWNERS.values():
        sql(f"INSERT INTO auth.users(id) VALUES ('{owner}')")
    size = Path("trial.pdf").stat().st_size
    prove_admission(size)
    prove_checkpoints(size)
    prove_takeover(size)
    uncertain_tokens = prove_uncertain_debit(size)
    assert EMBEDDINGS.read_text(encoding="utf-8").splitlines() == [
        "admission", "partial", "partial", "complete", "takeover", "uncertain",
    ]
    shared = "SELECT concat_ws('|', jobs, requests, tokens, upload_bytes) FROM study_usage.daily_usage WHERE owner=''"
    assert sql(shared) == f"5|6|{32 + uncertain_tokens}|{size * 5}"
    ledger_queries = (
        "SELECT row_to_json(t) FROM study_usage.work t ORDER BY owner, path, request_id",
        "SELECT row_to_json(t) FROM study_usage.daily_usage t ORDER BY day, owner",
        "SELECT row_to_json(t) FROM study_usage.pdf_batch_attempts t ORDER BY owner, path, request_id, first_chunk",
    )
    retained = tuple(map(sql, ledger_queries))
    for owner in OWNERS.values():
        sql(f"DELETE FROM auth.users WHERE id = '{owner}'")
    for relation in ("auth.users", "public.contents", "public.chunks", "public.ingestion_jobs", "storage.objects"):
        assert sql(f"SELECT count(*) FROM {relation}") == "0"
    assert sql("SELECT count(*) FROM study_usage.work WHERE completed AND expires_at = 0") == "4"
    assert sql("SELECT count(*) FROM study_usage.pdf_batch_attempts") == "6"
    assert tuple(map(sql, ledger_queries)) == retained
    print("VERIFIED PDF recovery. Six dispatch receipts and all prior ledger rows survived fixture cleanup.")


if __name__ == "__main__":
    assert Path.cwd() == Path("/work") and Path("/.dockerenv").is_file()
    assert {interface.name for interface in Path("/sys/class/net").iterdir()} == {"lo"}
    if len(sys.argv) == 1:
        run()
    else:
        worker(*sys.argv[1:])
