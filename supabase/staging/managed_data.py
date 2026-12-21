"""Manage the two synthetic fixtures for the local Step 3B runner."""

import time
from contextlib import contextmanager
from hashlib import sha256
from secrets import token_urlsafe
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import fitz
import httpx

USERS = "/auth/v1/admin/users"
LOGIN = "/auth/v1/token"
CONTENTS = "/rest/v1/contents"
OBJECT = "/storage/v1/object"
BUCKET = "materials"
LIST = f"{OBJECT}/list/{BUCKET}"
REPRESENTATION = {"Prefer": "return=representation"}
PDF = {"Content-Type": "application/pdf"}


class CleanupError(RuntimeError):
    """At least one fixture could not be removed or verified absent."""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def expect(response, statuses, label):
    if response.status_code >= 500:
        raise CleanupError("Network outcome uncertain. Recheck the recorded fixture IDs after pending writes settle.")
    require(response.status_code in statuses, f"{label} returned HTTP {response.status_code}.")
    return response


def payload(response):
    try:
        return response.json()
    except ValueError:
        raise RuntimeError("A managed API returned malformed JSON.") from None


def auth(session):
    return {"Authorization": f"Bearer {session['bearer']}"} if session.get("bearer") else {}


def users(admin):
    response = admin.get(USERS, params={"page": 1, "per_page": 3})
    users = payload(expect(response, (200,), "Auth fixture inventory"))["users"]
    require(
        isinstance(users, list) and len(users) <= 3 and all(isinstance(user, dict) for user in users),
        "Auth inventory was malformed or exceeded its requested size.",
    )
    return users


def object_names(remote, headers, prefix=""):
    response = remote.post(LIST, headers=headers, json={"prefix": prefix, "limit": 3})
    return [entry["name"] for entry in payload(expect(response, (200,), "Storage list"))]


def path(session, filename="lesson.pdf"):
    return f"{session['owner']}/{session['content']}/{filename}"


def query(content, owner=None):
    params = {"id": f"eq.{content}"}
    if owner:
        params["owner_id"] = f"eq.{owner}"
    return params


def rows(remote, headers, params=None):
    response = remote.get(CONTENTS, headers=headers, params=params)
    return payload(expect(response, (200,), "PostgREST read"))


def pdf(label):
    with fitz.open() as document:
        document.new_page().insert_text((48, 48), f"Synthetic private PDF {label}")
        data = document.tobytes()
    require(0 < len(data) < 32 * 1024, "Synthetic PDF exceeded the fixture bound.")
    return data


def lesson(content, label):
    return {
        "id": content,
        "title": f"Synthetic lesson {label}",
        "source_type": "pdf",
        "raw_text": f"Synthetic lesson {label}. A square has four equal sides and four right angles.",
        "status": "ready",
    }


def synthetic_user(remote, admin, session):
    email = session["email"]
    password = token_urlsafe(24)
    session["creation_attempted"] = True
    created = admin.post(USERS, json={"email": email, "password": password, "email_confirm": True})
    user = payload(expect(created, (200, 201), "Confirmed synthetic user creation"))
    require(user.get("email") == email, "Created user email differed from the expected fixture.")
    session["owner"] = str(UUID(user["id"]))
    print(f"Fixture {session['label']} owner {session['owner']}, object {path(session)}", flush=True)
    require(bool(user.get("email_confirmed_at")), "Synthetic user is unconfirmed.")
    endpoint = {"grant_type": "password"}
    wrong = remote.post(LOGIN, params=endpoint, json={"email": email, "password": "wrong"})
    expect(wrong, (400, 401), "Wrong-password request")
    login = remote.post(LOGIN, params=endpoint, json={"email": email, "password": password})
    session_data = payload(expect(login, (200,), "Password login"))
    require(session_data["user"]["id"] == session["owner"], "Password login returned the wrong identity.")
    session.update(bearer=session_data["access_token"], refresh=session_data["refresh_token"])
    require(
        all(isinstance(session[k], str) and session[k] for k in ("bearer", "refresh")),
        "Password login returned an incomplete session.",
    )
    identity = payload(expect(remote.get("/auth/v1/user", headers=auth(session)), (200,), "Auth identity check"))
    require(
        identity["id"] == session["owner"]
        and identity["role"] == "authenticated"
        and not identity.get("is_anonymous"),
        "Auth identity differed from the confirmed fixture.",
    )


def seed(remote, admin, session):
    fixture = lesson(session["content"], session["label"])
    response = remote.post(CONTENTS, headers={**auth(session), **REPRESENTATION}, json=fixture)
    actual = payload(expect(response, (201,), "Owner fixture lesson creation"))
    require(
        len(actual) == 1
        and all(actual[0].get(k) == v for k, v in fixture.items())
        and actual[0]["owner_id"] == session["owner"],
        "Lesson write changed its fixture or owner.",
    )
    data = pdf(session["label"])
    session["digest"] = sha256(data).hexdigest()
    response = admin.post(f"{OBJECT}/{BUCKET}/{path(session)}", content=data, headers=PDF)
    expect(response, (200, 201), "PDF fixture upload")
    print(f"Fixture {session['label']} PDF SHA-256 {session['digest']}")


def row_isolation(remote, client, proxy, session, other):
    owner = auth(session)
    peer = auth(other)
    own_id, other_id = session["content"], other["content"]
    local = {**proxy, **owner}
    own = payload(expect(client.get(f"/contents/{own_id}", headers=local), (200,), "Owner FastAPI lesson"))
    require(own["id"] == own_id and own["status"] == "ready", "Owner FastAPI lesson differed from the fixture.")
    listed = payload(expect(client.get("/contents", headers=local), (200,), "FastAPI lesson list"))["contents"]
    require([row["id"] for row in listed] == [own_id], "FastAPI list differed from the owner fixture.")
    expect(client.get(f"/contents/{other_id}", headers=local), (404,), "Foreign FastAPI lesson")

    target = query(other_id)
    before = rows(remote, peer, target)
    require(len(before) == 1 and before[0]["owner_id"] == other["owner"], "Peer lesson fixture is absent.")
    listing = rows(remote, owner)
    require(
        len(listing) == 1
        and (listing[0]["owner_id"], listing[0]["id"]) == (session["owner"], own_id)
        and rows(remote, owner, query(own_id)) == listing,
        "PostgREST owner queries differed from the fixture.",
    )
    require(rows(remote, owner, target) == [], "PostgREST exposed a foreign lesson.")
    require(rows(remote, peer, target) == before, "Foreign read changed the peer lesson.")
    headers = {**owner, **REPRESENTATION}
    update = remote.patch(CONTENTS, headers=headers, params=target, json={"title": "Unexpected edit"})
    require(
        payload(expect(update, (200,), "Foreign PostgREST update")) == [] and rows(remote, peer, target) == before,
        "Foreign update changed the peer lesson.",
    )
    deletion = remote.delete(CONTENTS, headers=headers, params=target)
    require(
        payload(expect(deletion, (200,), "Foreign PostgREST deletion")) == []
        and rows(remote, peer, target) == before,
        "Foreign deletion changed the peer lesson.",
    )

    forged = str(uuid4())
    session["forged"] = forged
    print(f"Negative insert probe {forged} for fixture {other['label']}", flush=True)
    response = remote.post(
        CONTENTS, headers=headers, json={**lesson(forged, "forged"), "owner_id": other["owner"]}
    )
    expect(response, (403,), "Foreign-owner PostgREST insert")
    require(
        rows(remote, peer, target) == before and rows(remote, peer, query(forged)) == [],
        "Foreign-owner insert changed fixture rows.",
    )


def storage_failure(response, statuses, label):
    # Storage sometimes reports the real denial status inside an HTTP 400 response.
    status = response.status_code
    if status == 400:
        data = payload(response)
        require(isinstance(data, dict), f"{label} returned an invalid Storage error.")
        status = str(data.get("statusCode"))
    require(
        str(status) in statuses and not response.content.startswith(b"%PDF-"),
        f"{label} did not return a Storage denial.",
    )
    if response.content:
        data = payload(response)
        require(
            isinstance(data, dict) and not any(data.get(key) for key in ("signedURL", "signedUrl", "url")),
            f"{label} returned an unexpected link.",
        )


def get_pdf(remote, headers, name):
    return remote.get(f"{OBJECT}/{BUCKET}/{name}", headers=headers)


def download(remote, session):
    response = expect(get_pdf(remote, auth(session), path(session)), (200,), "Owner PDF download")
    require(
        response.headers.get("Content-Type", "").split(";", 1)[0] == "application/pdf"
        and sha256(response.content).hexdigest() == session["digest"],
        "Owner PDF did not match the fixture.",
    )


def storage_isolation(remote, session, other):
    owner = auth(session)
    name = path(session)
    download(remote, session)
    sign = f"{OBJECT}/sign/{BUCKET}/{name}"
    for headers in (auth(other), {}):
        storage_failure(get_pdf(remote, headers, name), {"401", "403", "404"}, "Foreign PDF read")
        response = remote.post(sign, headers=headers, json={"expiresIn": 30})
        storage_failure(response, {"401", "403", "404"}, "Foreign PDF signing")
    request = remote.build_request("GET", f"{OBJECT}/public/{BUCKET}/{name}")
    for header in ("apikey", "authorization", "cookie"):
        request.headers.pop(header, None)
    public = remote.send(request)
    storage_failure(public, {"401", "403", "404"}, "Public PDF read")
    response = remote.post(sign, headers=owner, json={"expiresIn": 30})
    link = urlsplit(payload(expect(response, (200,), "Owner PDF signing"))["signedURL"])
    origin = urlsplit(str(remote.base_url))
    require(
        (link.scheme, link.netloc) in (("", ""), (origin.scheme, origin.netloc))
        and not link.fragment
        and link.path in (sign, sign.removeprefix("/storage/v1"))
        and bool(parse_qs(link.query).get("token")),
        "Owner signed link differed from the fixture path.",
    )

    prefix = name.rsplit("/", 1)[0]
    other_prefix = path(other).rsplit("/", 1)[0]
    require(object_names(remote, owner, prefix) == ["lesson.pdf"], "Owner Storage list differed from the fixture.")
    require(
        object_names(remote, owner, other_prefix) == [] and object_names(remote, {}, prefix) == [],
        "Storage list returned a private object to the wrong identity.",
    )

    replacement = pdf("replacement probe")
    headers = {**owner, **PDF}
    for target in (session, other):
        fresh = path(target, "extra.pdf")
        added = remote.post(f"{OBJECT}/{BUCKET}/{fresh}", headers=headers, content=replacement)
        storage_failure(added, {"401", "403", "404"}, "Direct PDF creation")
        storage_failure(get_pdf(remote, auth(target), fresh), {"401", "403", "404"}, "New PDF absence")
        updated = remote.put(f"{OBJECT}/{BUCKET}/{path(target)}", headers=headers, content=replacement)
        storage_failure(updated, {"401", "403", "404"}, "Direct PDF overwrite")
        download(remote, target)
        deleted = remote.request("DELETE", f"{OBJECT}/{BUCKET}", headers=owner, json={"prefixes": [path(target)]})
        if deleted.status_code in (200, 204):
            require(
                not deleted.content or payload(deleted) == [], "Direct PDF deletion reported a changed object."
            )
        else:
            storage_failure(deleted, {"401", "403", "404"}, "Direct PDF deletion")
        download(remote, target)


def delete_lesson(remote, client, proxy, session):
    local = {**proxy, **auth(session)}
    route = f"/contents/{session['content']}"
    expect(client.delete(route, headers=local), (200,), "Remove fixture lesson")
    expect(client.get(route, headers=local), (404,), "Read back deleted fixture lesson")
    require(rows(remote, auth(session), query(session["content"])) == [], "The fixture lesson still exists.")


def sign_out(remote, client, proxy, session):
    response = remote.post("/auth/v1/logout", headers=auth(session), params={"scope": "local"})
    expect(response, (204,), "Fixture logout")
    refresh = session.pop("refresh")
    session.pop("bearer")
    expect(client.get("/contents", headers=proxy), (401,), "Cleared FastAPI session")
    response = remote.post(LOGIN, params={"grant_type": "refresh_token"}, json={"refresh_token": refresh})
    expect(response, (400, 401), "Signed-out refresh rejection")


def finish(remote, admin, client, proxy, sessions, verify_expiry):
    first, second = sessions
    download(remote, first)
    delete_lesson(remote, client, proxy, first)
    response = get_pdf(remote, auth(first), path(first))
    storage_failure(response, {"401", "403", "404"}, "Removed parent PDF read")
    retained = expect(get_pdf(admin, {}, path(first)), (200,), "Privileged PDF read after parent deletion")
    require(sha256(retained.content).hexdigest() == first["digest"], "Parent deletion changed the stored PDF.")
    download(remote, second)
    old_bearer = first["bearer"]
    sign_out(remote, client, proxy, first)
    expect(
        client.get(f"/contents/{second['content']}", headers={**proxy, **auth(second)}),
        (200,),
        "Peer session after logout",
    )
    second["cleanup_bearer"] = second["bearer"]
    sign_out(remote, client, proxy, second)
    verify_expiry(old_bearer)


def cleanup(remote, admin, sessions):
    failures = []

    def attempt(label, action):
        try:
            return action()
        except Exception:  # noqa: BLE001 - always attempt the remaining independent cleanup steps
            failures.append(label)
            return None

    # The exact generated paths cover failed uploads and an unexpected accepted probe.
    names = [
        path(session, filename)
        for session in sessions
        if session.get("owner")
        for filename in ("lesson.pdf", "extra.pdf")
    ]
    if names:
        attempt(
            "Storage deletion",
            lambda: expect(
                admin.request("DELETE", f"{OBJECT}/{BUCKET}", json={"prefixes": names}),
                (200, 204),
                "Storage cleanup",
            ),
        )
        for name in names:
            attempt(
                "Storage readback",
                lambda name=name: storage_failure(get_pdf(admin, {}, name), {"404"}, "Removed PDF"),
            )
    attempt("Storage inventory", lambda: require(object_names(admin, {}) == [], "Fixture Storage remains."))

    def remove_row(content, owner, bearer):
        target = query(content, owner)
        headers = {"Authorization": f"Bearer {bearer}"}
        response = remote.delete(CONTENTS, headers=headers, params=target)
        expect(response, (200, 204), "Owner fixture cleanup")
        require(rows(remote, headers, target) == [], "Fixture lesson survived cleanup.")

    forged_ids = [session["forged"] for session in sessions if "forged" in session]
    for session in sessions:
        bearer = session.get("cleanup_bearer") or session.get("bearer")
        if bearer and session.get("owner"):
            for content in (session["content"], *forged_ids):
                attempt(
                    "Owner fixture cleanup", lambda c=content, o=session["owner"], b=bearer: remove_row(c, o, b)
                )

    # Reconcile an Auth create that committed without a response. Never delete a different email.
    expected = {session["email"] for session in sessions if session.get("creation_attempted")}
    inventory = attempt("Auth inventory", lambda: users(admin))
    owners = {(session["owner"], session["email"]) for session in sessions if session.get("owner")}
    for user in inventory or []:
        email = user.get("email")
        if email in expected:
            owner = attempt("Auth fixture ID", lambda user=user: str(UUID(user["id"])))
            if owner:
                owners.add((owner, email))
    for owner, email in sorted(owners):

        def remove_user(owner=owner, email=email):
            route = f"{USERS}/{owner}"
            identity = expect(admin.get(route), (200, 404), "Auth fixture ownership")
            if identity.status_code == 200:
                require(payload(identity).get("email") == email, "Auth cleanup email differed from the fixture.")
                expect(
                    admin.request("DELETE", route, json={"should_soft_delete": False}),
                    (200, 204, 404),
                    "Auth fixture deletion",
                )
            expect(admin.get(route), (404,), "Auth deletion readback")

        attempt("Auth fixture cleanup", remove_user)
    attempt("Auth inventory readback", lambda: require(users(admin) == [], "Fixture Auth users remain."))
    for session in sessions:
        session.pop("bearer", None)
        session.pop("refresh", None)
        session.pop("cleanup_bearer", None)
    if failures:
        raise CleanupError(f"Fixture cleanup could not verify {', '.join(sorted(set(failures)))}.")
    print("Verified fixture cleanup through Storage, owner lesson reads and Auth.")


@contextmanager
def fixtures(remote, admin, client, proxy, begin_cleanup, verify_expiry, read_expiry):
    require(
        not remote.follow_redirects and not admin.follow_redirects and remote.base_url == admin.base_url,
        "Managed HTTP clients must share a fixed project with redirects disabled.",
    )
    require(users(admin) == [] and object_names(admin, {}) == [], "Staging fixture inventory must be empty.")
    nonce = uuid4().hex
    sessions = [
        {"label": label, "email": f"step3b-{nonce}-{label.lower()}@example.invalid", "content": str(uuid4())}
        for label in ("A", "B")
    ]
    try:
        for session in sessions:
            print(f"Preparing {session['email']} with lesson {session['content']}", flush=True)
            synthetic_user(remote, admin, session)
            session["expires"] = read_expiry(session, time.time())
            require(
                session["owner"] != next((item.get("owner") for item in sessions if item is not session), None),
                "Fixture Auth identities were not distinct.",
            )
            seed(remote, admin, session)
        require(sessions[0]["digest"] != sessions[1]["digest"], "Fixture PDF digests were identical.")
        expect(client.get("/contents", headers=proxy), (401,), "Missing bearer")
        expect(
            client.get("/contents", headers={**proxy, "Authorization": "Bearer invalid"}), (401,), "Invalid bearer"
        )
        expect(client.get("/contents", headers=auth(sessions[0])), (403,), "Direct FastAPI access")
        for session, other in (sessions, sessions[::-1]):
            row_isolation(remote, client, proxy, session, other)
            storage_isolation(remote, session, other)
            print(f"Fixture {session['label']} owner readbacks matched and foreign access was denied.")
        for session in sessions:
            require(
                object_names(admin, {}, path(session).rsplit("/", 1)[0]) == ["lesson.pdf"],
                "Privileged Storage readback found an unexpected fixture object.",
            )
        yield sessions
        finish(remote, admin, client, proxy, sessions, verify_expiry)
    except httpx.TransportError:
        raise CleanupError(
            "Network outcome uncertain. Recheck the recorded fixture IDs after pending writes settle."
        ) from None
    except (httpx.HTTPError, KeyError, TypeError, AttributeError, ValueError):
        raise RuntimeError("Managed fixture request or response validation failed.") from None
    finally:
        try:
            begin_cleanup()
        finally:
            cleanup(remote, admin, sessions)
