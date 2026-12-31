"""Capture the protected synthetic staging source from the local backup job."""

import re
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from backup import (
    BASELINE,
    auth_restore_policy,
    capture_database,
    digest,
    encoded,
    protect_windows,
    settings,
    write_encrypted_backup,
)
from psycopg import IsolationLevel, connect

PHASE5_SOURCE = "3695a89a154f979266ad2c94e1ed86a2a7655d89"
PHASE5_IMAGE = "sha256:8ed977472e44138e2fc44f5f8a1d8d7537c1061497882c7ff7bf7e32e211d293"
PHASE6_SOURCE = "0bd98bdbffb4888e195aa67e7b42de2b0c2eb966"
ISOLATED_AUTH_POLICY = {"jwt_exp": 3600, "password_min_length": 6}
OBJECTS = """SELECT bucket_id, name, metadata->>'size', updated_at
             FROM storage.objects ORDER BY bucket_id, name"""


def capture(source, meter_totals, runtime_revision):
    started = time.monotonic()
    fixture = source.read_json("step23-release-fixture.json")
    fixture_path = f"{fixture['owner']}/{fixture['lesson']}/restore-check.pdf"
    secret = source.credentials()["SUPABASE_STAGING_STORAGE_KEY"]
    with source.http(source.REF, source.public_key()) as auth_api:
        auth_settings = source.ok(auth_api.get("/auth/v1/settings"), 200).json()
        auth = auth_restore_policy(auth_settings, ISOLATED_AUTH_POLICY)

    with source.http(source.REF, secret) as storage:
        bucket = source.ok(storage.get("/storage/v1/bucket/materials"), 200).json()
        if bucket["public"] or bucket["file_size_limit"] != 4194304 or bucket["allowed_mime_types"] != ["application/pdf"]:
            raise ValueError("Staging storage must be private and use the approved PDF limits.")

    with connect(**source.connection_settings()) as db:
        db.read_only = True
        db.isolation_level = IsolationLevel.REPEATABLE_READ
        if db.execute("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()").fetchone() != (True,):
            raise ValueError("The staging backup requires TLS.")
        people = db.execute("SELECT id::text, email FROM auth.users ORDER BY id").fetchall()
        ids = {owner for owner, _ in people}
        if not {fixture["owner"], fixture["outsider"]} <= ids or any(
            not re.fullmatch(r"[^@]+@example\.invalid", email or "") for _, email in people
        ):
            raise ValueError("The backup only accepts the known synthetic staging accounts.")
        objects = db.execute(OBJECTS).fetchall()
        if len(objects) > 30 or not any(name == fixture_path for _, name, _, _ in objects):
            raise ValueError("The synthetic restore fixture is missing or the approved object limit was exceeded.")
        if any(bucket_id != "materials" or name.split("/")[0] not in ids or not name.endswith(".pdf")
               or not 0 < int(size) <= 4194304 for bucket_id, name, size, _ in objects):
            raise ValueError("An unexpected object was found in staging storage.")
        if db.execute("SELECT EXISTS (SELECT FROM study_usage.work WHERE expires_at > extract(epoch FROM now()))").fetchone()[0]:
            raise ValueError("Staging work must be idle before capture.")
        archive = capture_database(db)
        archive.update(source=source.REF, auth=auth, fixture=fixture, outsider_email=dict(people)[fixture["outsider"]],
                       meter=meter_totals(db))

    if tuple(archive["migrations"]) == BASELINE:
        archive.update(revision=PHASE5_SOURCE, image=PHASE5_IMAGE, digest=PHASE5_IMAGE)
    else:
        archive["revision"] = PHASE6_SOURCE

    files = []
    fixture_sha = source.read_json("step24-managed-restore-result.json")["storage_pdf_sha256"]
    with source.http(source.REF, secret) as storage:
        for _, name, size, _ in objects:
            data = source.ok(storage.get("/storage/v1/object/materials/" + quote(name, safe="/")), 200).content
            checksum = digest(data)
            if len(data) != int(size) or not data.startswith(b"%PDF-") or (name == fixture_path and checksum != fixture_sha):
                raise ValueError("A staging PDF differs from the capture inventory or the known fixture.")
            files.append({"path": name, "sha256": checksum, "bytes": encoded(data)})
    with connect(**source.connection_settings()) as check:
        check.read_only = True
        settings(check)
        if check.execute(OBJECTS).fetchall() != objects or meter_totals(check) != archive["meter"]:
            raise ValueError("Staging Storage or metered work changed during capture.")

    backup_dir = source.PROOF / "pilot-candidate/backups"
    receipt = write_encrypted_backup(backup_dir, archive, files, protect_windows, metadata={
        "digest": archive.get("digest"), "capture_seconds": round(time.monotonic() - started, 3),
        "storage_pdf_sha256": fixture_sha, "meter": archive["meter"], "read_only_source": True,
        "auth_settings_source": "public settings and isolated restore policy", "backup_code_commit": runtime_revision,
    })
    cutoff = datetime.now(UTC) - timedelta(days=30)
    for item in backup_dir.iterdir():
        if item.is_symlink() or not item.is_file():
            continue
        valid = re.fullmatch(r"(\d{8}T\d{12}Z)-(database\.dpapi|storage-\d{2}\.dpapi|receipt\.json)", item.name)
        if valid and datetime.strptime(valid[1], "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC) < cutoff:
            item.unlink()
    return receipt, len(archive["tables"]), len(files)
