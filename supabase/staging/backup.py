"""Capture and restore the synthetic staging tables and their identity sequences."""

import base64
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from psycopg import IsolationLevel, sql

BASELINE = (
    "20261218000000", "20261220000000", "20261221201123", "20261226145500",
    "20261227143000", "20261229150000", "20261229160000", "20261229170000",
)
PHASE6 = (*BASELINE, "20261230142331", "20261230180023", "20261231155314")
APP = (
    "contents", "chunks", "study_versions", "flashcards", "quizzes", "quiz_attempts",
    "chat_history", "study_progress", "ingestion_jobs", "flashcard_reviews", "study_materials",
)
REVIEWS = ("flashcard_review_events", "flashcard_review_state")
METER = ("work", "daily_usage", "pdf_batch_attempts", "provider_spend_reservations")
HISTORY = "supabase_migrations.schema_migrations"


def tables_for(versions):
    versions = tuple(versions)
    if versions not in (BASELINE, PHASE6):
        raise ValueError("The staging migration ledger is neither at the baseline nor at the complete Phase 6.")
    public = APP if versions == BASELINE else (*APP, *REVIEWS)
    return ("auth.users", "auth.identities", *(f"public.{name}" for name in public),
            *(f"study_usage.{name}" for name in METER), HISTORY)


def auth_restore_policy(settings, local_policy):
    providers = settings.get("external", {})
    if settings.get("disable_signup") is not True or providers.get("email") is not True \
            or providers.get("anonymous_users") is not False or type(settings.get("mailer_autoconfirm")) is not bool:
        raise ValueError("Staging Auth must allow existing email sign-ins with registration and anonymous sign-in closed.")
    return {
        "disable_signup": True,
        "external_email_enabled": True,
        "mailer_autoconfirm": settings["mailer_autoconfirm"],
        "jwt_exp": local_policy["jwt_exp"],
        "password_min_length": local_policy["password_min_length"],
    }


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(data):
    return base64.b64encode(data).decode("ascii")


def table_info(db, name):
    columns = [row[0] for row in db.execute("""
        SELECT attname FROM pg_attribute WHERE attrelid = %s::regclass
          AND attnum > 0 AND NOT attisdropped AND attgenerated = '' ORDER BY attnum
    """, (name,))]
    primary = [row[0] for row in db.execute("""
        SELECT attname FROM pg_index
        CROSS JOIN LATERAL unnest(indkey) WITH ORDINALITY AS key(attnum, position)
        JOIN pg_attribute ON attrelid = indrelid AND pg_attribute.attnum = key.attnum
        WHERE indisprimary AND indrelid = %s::regclass ORDER BY key.position
    """, (name,))]
    if not columns or not primary:
        raise ValueError(f"Missing recoverable table or primary key for {name}.")
    return columns, primary


def owned_sequences(db, name):
    return db.execute("""
        SELECT col.attname, ns.nspname, seq.relname
        FROM pg_attribute AS col
        JOIN pg_depend AS dep ON dep.refobjid = col.attrelid AND dep.refobjsubid = col.attnum
        JOIN pg_class AS seq ON seq.oid = dep.objid AND seq.relkind = 'S'
        JOIN pg_namespace AS ns ON ns.oid = seq.relnamespace
        WHERE col.attrelid = %s::regclass AND dep.classid = 'pg_class'::regclass
          AND dep.refclassid = 'pg_class'::regclass AND dep.deptype IN ('a', 'i')
        ORDER BY col.attname
    """, (name,)).fetchall()


def dump_table(db, name, columns, primary):
    query = sql.SQL("COPY (SELECT {} FROM {} ORDER BY {}) TO STDOUT WITH (FORMAT csv)").format(
        sql.SQL(", ").join(map(sql.Identifier, columns)), sql.Identifier(*name.split(".")),
        sql.SQL(", ").join(map(sql.Identifier, primary)),
    )
    with db.cursor().copy(query) as copy:
        return b"".join(bytes(part) for part in copy)


def settings(db):
    db.execute("SET LOCAL TIME ZONE 'UTC'")
    db.execute("SET LOCAL extra_float_digits = 3")
    db.execute("SET LOCAL statement_timeout = '45s'")


def capture_database(db):
    """Run in the caller's read-only repeatable-read transaction."""
    if db.read_only is not True or db.isolation_level != IsolationLevel.REPEATABLE_READ:
        raise ValueError("Capture requires a read-only repeatable-read transaction.")
    settings(db)
    versions = [row[0] for row in db.execute("SELECT version FROM supabase_migrations.schema_migrations ORDER BY version")]
    names = tables_for(versions)
    for schema in ("public", "study_usage"):
        actual = {row[0] for row in db.execute("""
            SELECT relname FROM pg_class JOIN pg_namespace ON pg_namespace.oid = relnamespace
            WHERE nspname = %s AND relkind IN ('r', 'p')
        """, (schema,))}
        if actual != {name.split(".")[1] for name in names if name.startswith(schema + ".")}:
            raise ValueError(f"Unexpected table inventory in {schema}.")
    archived, counts, sequences = {}, {}, {}
    for name in names:
        columns, primary = table_info(db, name)
        raw = dump_table(db, name, columns, primary)
        archived[name] = {"columns": columns, "content": encoded(raw), "sha256": digest(raw)}
        counts[name] = db.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(*name.split(".")))).fetchone()[0]
        for column, schema, sequence in owned_sequences(db, name):
            last, called = db.execute(sql.SQL("SELECT last_value, is_called FROM {}").format(
                sql.Identifier(schema, sequence),
            )).fetchone()
            sequences[f"{name}.{column}"] = [last, called]
    return {
        "recovery_point_utc": db.execute("SELECT transaction_timestamp()").fetchone()[0].isoformat(),
        "migrations": versions, "tables": archived, "counts": counts, "sequences": sequences,
    }


def restore_database(db, snapshot):
    """Load into a fresh, socket-only database with the matching schema installed."""
    settings(db)
    if not db.execute("SELECT inet_server_addr() IS NULL").fetchone()[0]:
        raise ValueError("Recovery requires a local Unix socket.")
    names = tables_for(snapshot["migrations"])
    if snapshot["tables"].keys() != set(names):
        raise ValueError("The snapshot table manifest is incomplete.")
    if any(db.execute(sql.SQL("SELECT EXISTS (SELECT FROM {})").format(
        sql.Identifier(*name.split(".")),
    )).fetchone()[0] for name in names):
        raise ValueError("Restore target must have empty tables and an empty migration ledger.")

    review_schema = tuple(snapshot["migrations"]) == PHASE6
    if review_schema:
        db.execute("ALTER TABLE public.flashcards DISABLE TRIGGER assign_flashcard_identity")
    targets = {}
    for name in names:
        record = snapshot["tables"][name]
        columns, _ = table_info(db, name)
        if columns != record["columns"]:
            raise ValueError(f"Restore target has different columns for {name}.")
        raw = base64.b64decode(record["content"], validate=True)
        if digest(raw) != record["sha256"]:
            raise ValueError(f"Invalid archive checksum for {name}.")
        query = sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT csv)").format(
            sql.Identifier(*name.split(".")), sql.SQL(", ").join(map(sql.Identifier, columns)),
        )
        with db.cursor().copy(query) as copy:
            copy.write(raw)
        for column, schema, sequence in owned_sequences(db, name):
            targets[f"{name}.{column}"] = sql.Identifier(schema, sequence).as_string(db)
    if review_schema:
        db.execute("ALTER TABLE public.flashcards ENABLE TRIGGER assign_flashcard_identity")
    if targets.keys() != snapshot["sequences"].keys():
        raise ValueError("The snapshot identity sequence manifest does not match the target.")
    for name, (last, called) in snapshot["sequences"].items():
        db.execute("SELECT setval(%s::regclass, %s, %s)", (targets[name], last, called))


def write_encrypted_backup(directory, snapshot, storage, protect, *, metadata=None):
    """Publish a receipt only after each ciphertext decrypts to the original bytes."""
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")

    def write_record(name, value):
        payload = encoded(json.dumps(value).encode())
        ciphertext = protect(payload, True)
        if ciphertext == payload or protect(ciphertext, False) != payload:
            raise ValueError("Encrypted backup failed its round-trip verification.")
        with (directory / name).open("x", encoding="ascii") as file:
            file.write(ciphertext)
        return name

    database = write_record(f"{stamp}-database.dpapi", snapshot)
    objects = [write_record(f"{stamp}-storage-{i:02d}.dpapi", item) for i, item in enumerate(storage)]
    receipt = {key: snapshot[key] for key in ("revision", "recovery_point_utc", "migrations", "counts")}
    receipt.update(metadata or {})
    receipt.update(database_file=database, storage_files=objects,
                   archive_completed_utc=datetime.now(UTC).isoformat(), encrypted_round_trip=True)
    path = directory / f"{stamp}-receipt.json"
    with path.open("x", encoding="ascii") as file:
        json.dump(receipt, file, indent=2)
    return path


def protect_windows(payload, encrypt):
    """Use the current Windows account's DPAPI without putting data on the command line."""
    operation = "Protect" if encrypt else "Unprotect"
    command = (
        "$v=[Convert]::FromBase64String([Console]::In.ReadToEnd()); "
        f"$out=[Security.Cryptography.ProtectedData]::{operation}"
        "($v,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser); "
        "[Convert]::ToBase64String($out)"
    )
    result = subprocess.run(["pwsh.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                            input=payload, text=True, capture_output=True, timeout=60)
    if result.returncode or not result.stdout.strip():
        raise ValueError("Windows DPAPI could not process the backup.")
    return result.stdout.strip()


def read_encrypted_backup(receipt_path, protect):
    receipt = json.loads(receipt_path.read_text(encoding="ascii"))

    def read_record(name):
        path = receipt_path.parent / name
        if Path(name).name != name or path.is_symlink() or path.suffix != ".dpapi":
            raise ValueError("Unexpected encrypted backup path.")
        payload = protect(path.read_text(encoding="ascii"), False)
        return json.loads(base64.b64decode(payload, validate=True))

    snapshot = read_record(receipt["database_file"])
    if any(snapshot[key] != receipt[key] for key in ("revision", "recovery_point_utc", "migrations", "counts")):
        raise ValueError("The recovery receipt does not describe the encrypted database.")
    storage = [read_record(name) for name in receipt["storage_files"]]
    for item in storage:
        if digest(base64.b64decode(item["bytes"], validate=True)) != item["sha256"]:
            raise ValueError("A decrypted private object has an invalid checksum.")
    return snapshot, storage
