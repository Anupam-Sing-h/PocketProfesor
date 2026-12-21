"""Exercise the real staging quiz route and verify the private usage ledger."""

from uuid import UUID, uuid4

from psycopg.errors import InsufficientPrivilege

QUIZ_TOKENS = 17
GLOBAL_REQUEST_CAP = 2
ZERO_USAGE = (0, 0, 0, 0)


class MeterCheckFailed(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise MeterCheckFailed(message)


def utc_day(db):
    return db.execute("SELECT (clock_timestamp() AT TIME ZONE 'UTC')::date").fetchone()[0]


def check_privileges(db):
    require(
        db.execute("""
            SELECT session_user = 'api_meter' AND current_user = 'study_meter'
                AND current_setting('transaction_read_only') = 'on'
        """).fetchone()
        == (True,),
        "Meter read used an unexpected identity or transaction mode",
    )
    require(
        db.execute("""
            SELECT NOT EXISTS (
                SELECT FROM pg_roles
                WHERE rolname IN (session_user, current_user)
                    AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
            ) AND NOT EXISTS (
                SELECT FROM pg_roles
                WHERE rolname NOT IN (session_user, current_user)
                    AND (pg_has_role(session_user, oid, 'MEMBER')
                         OR pg_has_role(current_user, oid, 'MEMBER'))
            ) AND NOT EXISTS (
                SELECT FROM pg_auth_members
                WHERE member = (SELECT oid FROM pg_roles WHERE rolname = session_user)
                    AND admin_option
            )
        """).fetchone()
        == (True,),
        "Meter login or role has additional database privileges",
    )
    require(
        db.execute("""
            SELECT NOT EXISTS (
                SELECT FROM (VALUES ('authenticated'), ('anon')) AS visitor(role_name)
                CROSS JOIN (VALUES ('study_usage.daily_usage'), ('study_usage.work')) AS ledger(relation)
                WHERE has_schema_privilege(role_name, 'study_usage', 'USAGE, CREATE')
                    OR pg_has_role(role_name, 'study_meter', 'MEMBER')
                    OR has_table_privilege(role_name, relation,
                        'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
                    OR has_any_column_privilege(role_name, relation, 'SELECT, INSERT, UPDATE')
            )
        """).fetchone()
        == (True,),
        "Public or authenticated role can access the meter",
    )
    require(
        db.execute("""
            SELECT NOT has_any_column_privilege(session_user, 'public.contents', 'SELECT, INSERT, UPDATE')
                AND NOT has_any_column_privilege(current_user, 'public.contents', 'SELECT, INSERT, UPDATE')
                AND NOT has_table_privilege(session_user, 'public.contents', 'DELETE, TRUNCATE')
                AND NOT has_table_privilege(current_user, 'public.contents', 'DELETE, TRUNCATE')
        """).fetchone()
        == (True,),
        "Meter login or role can access lessons",
    )
    try:
        with db.transaction():
            db.execute("SELECT id FROM public.contents LIMIT 1")
    except InsufficientPrivilege:
        return
    raise MeterCheckFailed("Meter role can read lessons")


def check_usage(db, day, owners, counts):
    require(utc_day(db) == day, "Meter run crossed midnight UTC")
    rows = db.execute(
        """
        SELECT owner, jobs, requests, tokens, upload_bytes
        FROM study_usage.daily_usage WHERE day = %s AND owner = ANY(%s)
    """,
        (day, list(owners)),
    ).fetchall()
    totals = {owner: (jobs, requests, tokens, upload) for owner, jobs, requests, tokens, upload in rows}
    expected = [(count, count, count * QUIZ_TOKENS, 0) for count in counts]
    require(
        [totals.get(owner, ZERO_USAGE) for owner in owners] == expected,
        "Durable meter totals differ from the expected jobs, requests, tokens or upload bytes",
    )
    require(
        db.execute("""
            SELECT NOT EXISTS (
                SELECT FROM study_usage.work
                WHERE expires_at > EXTRACT(EPOCH FROM clock_timestamp())
            )
        """).fetchone()
        == (True,),
        "Meter has an active lease",
    )


def preflight(ledger):
    """Read the ledger prerequisites before creating any managed fixtures."""
    with ledger() as db:
        check_privileges(db)
        day = utc_day(db)
        check_usage(db, day, ("",), (0,))
    print(
        "Meter preflight verified restricted roles, zero shared usage today and no active leases",
        flush=True,
    )
    return day


def rest_headers(session):
    return {"Authorization": f"Bearer {session['bearer']}"}


def check_private_schema(remote, sessions):
    for session in sessions:
        for relation in ("daily_usage", "work"):
            response = remote.get(
                f"/rest/v1/{relation}",
                headers={**rest_headers(session), "Accept-Profile": "study_usage"},
            )
            require(
                response.status_code == 406 and response.json().get("code") == "PGRST106",
                "PostgREST exposed the private meter schema",
            )


def check_versions(remote, sessions, versions):
    content_ids = ",".join(session["content"] for session in sessions)
    for session in sessions:
        response = remote.get(
            "/rest/v1/study_versions",
            headers=rest_headers(session),
            params={
                "select": "owner_id,content_id,id,kind,request_id,active",
                "content_id": f"in.({content_ids})",
            },
        )
        owner = session["owner"]
        expected = [versions[owner]] if owner in versions else []
        require(
            response.status_code == 200 and response.json() == expected,
            "Saved fixture quiz versions differ from the generation results",
        )


def check_work(db, owners, versions):
    rows = db.execute(
        """
        SELECT owner, path, request_id, kind, expires_at, completed
        FROM study_usage.work WHERE owner = ANY(%s)
    """,
        (list(owners),),
    ).fetchall()
    expected = [
        (owner, "/generate-quiz", version["request_id"], "generation", 0, True)
        for owner, version in versions.items()
    ]
    require(
        sorted(rows) == sorted(expected),
        "Fixture quiz work records differ from the saved versions",
    )


def quiz_request(content):
    return {"content_id": content, "request_id": str(uuid4())}


def exercise_meter(open_worker, sessions, remote, ledger, *, expected_day=None):
    """Check ownership, two successful calls, replay and quotas through three local workers."""
    a, b = sessions
    owners = (a["owner"], b["owner"])
    require(
        len(set(owners)) == 2 and a["content"] != b["content"],
        "Meter fixtures are not distinct",
    )
    versions = {}
    with ledger() as db:
        day = utc_day(db)
        require(
            expected_day is None or day == expected_day,
            "Meter run crossed midnight UTC",
        )
        check_usage(db, day, (*owners, ""), (0, 0, 0))
        check_work(db, owners, versions)
    check_private_schema(remote, sessions)
    check_versions(remote, sessions, versions)

    first = quiz_request(a["content"])
    second = quiz_request(b["content"])
    batches = (
        (
            1,
            (
                (
                    "A requests B's lesson",
                    a,
                    quiz_request(b["content"]),
                    404,
                    (0, 0, 0),
                ),
                ("A generates a quiz", a, first, 200, (1, 0, 1)),
            ),
        ),
        (
            1,
            (
                ("A replays after restart", a, first, 200, (1, 0, 1)),
                (
                    "A reaches the account cap",
                    a,
                    quiz_request(a["content"]),
                    429,
                    (1, 0, 1),
                ),
                ("B generates a quiz", b, second, 200, (1, 1, 2)),
            ),
        ),
        (
            2,
            (
                (
                    "B reaches the shared cap after restart",
                    b,
                    quiz_request(b["content"]),
                    429,
                    (1, 1, 2),
                ),
            ),
        ),
    )
    prior_calls = 0
    for user_cap, steps in batches:
        with open_worker(user_cap, GLOBAL_REQUEST_CAP) as (client, models):
            require(not models.counts(), "Provider counter is not fresh")
            for label, session, body, status, counts in steps:
                with ledger() as db:
                    require(utc_day(db) == day, "Meter run crossed midnight UTC")
                response = client.post("/generate-quiz", headers=rest_headers(session), json=body)
                require(
                    response.status_code == status,
                    f"{label} returned HTTP {response.status_code}, expected {status}",
                )
                if status == 429:
                    require(
                        response.json().get("error_code") == "daily_usage_limit",
                        f"{label} missed the daily limit",
                    )
                if status == 200:
                    quiz = response.json()
                    require(
                        quiz["content_id"] == session["content"] and len(quiz["questions"]) == 8,
                        f"{label} returned the wrong quiz",
                    )
                    owner = session["owner"]
                    saved = {
                        "owner_id": owner,
                        "content_id": session["content"],
                        "id": str(UUID(quiz["version_id"])),
                        "kind": "quiz",
                        "request_id": body["request_id"],
                        "active": True,
                    }
                    require(
                        versions.setdefault(owner, saved) == saved,
                        f"{label} changed the saved version",
                    )
                new_calls = counts[-1] - prior_calls
                require(
                    models.counts() == ({"quiz": new_calls} if new_calls else {}),
                    f"{label} dispatched unexpected provider calls",
                )
                with ledger() as db:
                    check_usage(db, day, (*owners, ""), counts)
                    check_work(db, owners, versions)
                check_versions(remote, sessions, versions)
                print(
                    f"{label} returned HTTP {status}. SQL requests A/B/shared "
                    f"{'/'.join(map(str, counts))}. Shared tokens {counts[-1] * QUIZ_TOKENS}. "
                    f"Counted quiz calls {prior_calls + new_calls}.",
                    flush=True,
                )
        prior_calls += new_calls
    require(
        set(versions) == set(owners) and versions[owners[0]]["id"] != versions[owners[1]]["id"],
        "Expected two distinct saved quiz versions",
    )
    print(
        "Meter readback verified two saved quiz versions and zero active leases",
        flush=True,
    )
