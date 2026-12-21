"""Local Auth and Storage stand-ins backed by the migrated isolation policies."""

import json
import os
import time
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from typing import ClassVar
from urllib.parse import urlsplit
from uuid import uuid4

import fitz
import httpx
import jwt
import psycopg
from accounts import Gateway as AccountGateway
from accounts import headers, secret
from smoke_ids import CONTENT, USER_A, USER_B

PUBLIC = {"apikey": "synthetic"}
ADMIN = {**PUBLIC, "X-Fixture-Setup": token_urlsafe(32)}
PASSWORDS = {"a@example.invalid": token_urlsafe(24), "b@example.invalid": token_urlsafe(24)}
USERS = (("A", "a@example.invalid", USER_A, 300), ("B", "b@example.invalid", USER_B, 900))
STORAGE = "/storage/v1/object"
BUCKET = "materials"
NAMES = {user: f"{user}/{CONTENT[user]}/{label.lower()}.pdf" for label, _, user, _ in USERS}
DIGESTS = {}


def database():
    return psycopg.connect(host="/work", dbname="pp_stage", user="postgres")


class Gateway(AccountGateway):
    clock = 0
    files: ClassVar[dict[str, bytes]] = {}
    links: ClassVar[dict[str, tuple[str, float]]] = {}
    signed_out: ClassVar[set[str]] = set()

    def claims(self):
        authorization = self.headers.get("Authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme != "Bearer":
            raise jwt.InvalidTokenError()
        claims = jwt.decode(token, secret, algorithms=["HS256"])
        if claims["exp"] <= time.time() + self.clock:
            raise jwt.ExpiredSignatureError()
        return claims

    def reply(self, status, body=b"", content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def reply_json(self, status, data):
        self.reply(status, json.dumps(data).encode())

    def body(self):
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 <= size < 32 * 1024:
            raise ValueError()
        return self.rfile.read(size)

    def auth(self):
        if self.headers.get("apikey") != PUBLIC["apikey"]:
            return self.reply(401)
        if self.command == "POST" and self.path == "/auth/v1/token?grant_type=password":
            payload = json.loads(self.body())
            for _, email, user, seconds in USERS:
                if payload.get("email") == email and compare_digest(payload.get("password", ""), PASSWORDS[email]):
                    token = headers(user, seconds)["Authorization"].removeprefix("Bearer ")
                    return self.reply_json(200, {"access_token": token, "user": {"id": user}})
            return self.reply(400)
        claims = self.claims()
        if self.command == "GET" and self.path == "/auth/v1/user":
            return self.reply_json(200, dict(claims, id=claims["sub"]))
        if self.command == "POST" and self.path == "/auth/v1/logout?scope=local":
            self.signed_out.add(claims["sub"])
            return self.reply(204)
        return self.reply(404)

    def storage(self, path):
        first, _, remainder = path.removeprefix(STORAGE + "/").partition("/")
        operation = first if first in {"public", "list", "sign", "signed"} else "object"
        if operation == "signed":
            link = self.links.get(remainder)
            if self.command == "GET" and link is not None:
                name, expires = link
                if time.monotonic() < expires and name in self.files:
                    return self.reply(200, self.files[name], "application/pdf")
            return self.reply(404)
        bucket, _, name = (path.removeprefix(STORAGE + "/") if operation == "object" else remainder).partition("/")
        if bucket != BUCKET:
            return self.reply(404)
        admin = compare_digest(self.headers.get("X-Fixture-Setup", ""), ADMIN["X-Fixture-Setup"])
        claims = self.claims() if self.headers.get("Authorization") else {}
        if operation != "public" and self.headers.get("apikey") != PUBLIC["apikey"]:
            return self.reply(401)
        with database() as conn:
            if operation == "public":
                public = conn.execute("SELECT public FROM storage.buckets WHERE id=%s", (bucket,)).fetchone()
                if self.command == "GET" and public == (True,) and name in self.files:
                    return self.reply(200, self.files[name], "application/pdf")
                return self.reply(404)
            if not admin:
                conn.execute("SET LOCAL ROLE authenticated" if claims else "SET LOCAL ROLE anon")
                conn.execute("SELECT set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
            keys = (bucket, name)
            if operation == "list" and self.command == "POST":
                prefix = json.loads(self.body())["prefix"]
                rows = conn.execute(
                    "SELECT name FROM storage.objects WHERE bucket_id=%s AND starts_with(name, %s) ORDER BY name",
                    (bucket, prefix),
                )
                return self.reply_json(200, [{"name": row[0]} for row in rows])
            if self.command == "GET" or operation == "sign":
                visible = conn.execute(
                    "SELECT 1 FROM storage.objects WHERE bucket_id=%s AND name=%s", keys,
                ).fetchone()
                if not visible or name not in self.files:
                    return self.reply(404)
                if operation == "sign":
                    expires_in = int(json.loads(self.body())["expiresIn"])
                    if not 1 <= expires_in <= 60:
                        return self.reply(400)
                    token = token_urlsafe(24)
                    self.links[token] = (name, time.monotonic() + expires_in)
                    return self.reply_json(200, {"signedURL": f"{STORAGE}/signed/{token}"})
                return self.reply(200, self.files[name], "application/pdf")
            if self.command == "DELETE":
                updated = conn.execute("DELETE FROM storage.objects WHERE bucket_id=%s AND name=%s", keys).rowcount
                conn.commit()
                if updated:
                    self.files.pop(name, None)
                    return self.reply(204)
                return self.reply(404)
            data = self.body()
            if self.headers.get("Content-Type") != "application/pdf" or not data.startswith(b"%PDF-"):
                return self.reply(415)
            if self.command == "POST":
                updated = conn.execute("INSERT INTO storage.objects (bucket_id,name) VALUES (%s,%s)", keys).rowcount
            else:
                updated = conn.execute(
                    "UPDATE storage.objects SET name=%s WHERE bucket_id=%s AND name=%s", (name, *keys),
                ).rowcount
            conn.commit()
            if updated:
                self.files[name] = data
                return self.reply(201 if self.command == "POST" else 200)
            return self.reply(404)

    def dispatch(self):
        path = urlsplit(self.path).path
        try:
            if path.startswith("/auth/v1/"):
                return self.auth()
            if path.startswith(STORAGE + "/"):
                return self.storage(path)
        except jwt.InvalidTokenError:
            return self.reply(401)
        except psycopg.errors.InsufficientPrivilege:
            return self.reply(403)
        except (KeyError, ValueError, TypeError):
            return self.reply(400)
        return self.forward()

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = dispatch


def transport():
    return httpx.Client(base_url=os.environ["SUPABASE_URL"], headers=PUBLIC, trust_env=False, timeout=10)


def expect(response, status, label):
    assert response.status_code == status, f"{label}: expected HTTP {status}, got {response.status_code}"
    return response


def pdf(text):
    with fitz.open() as doc:
        doc.new_page().insert_text((50, 50), text)
        data = doc.tobytes()
    assert 0 < len(data) < 32 * 1024
    return data


def storage_path(name):
    return f"{STORAGE}/{BUCKET}/{name}"


def list_objects(remote, auth, prefix=""):
    response = remote.post(f"{STORAGE}/list/{BUCKET}", headers=auth, json={"prefix": prefix})
    return [item["name"] for item in expect(response, 200, "Storage list").json()]


def download(remote, auth, user):
    response = expect(remote.get(storage_path(NAMES[user]), headers=auth), 200, "Owner PDF download")
    assert response.headers["Content-Type"] == "application/pdf"
    assert sha256(response.content).hexdigest() == DIGESTS[user], "PDF digest mismatch"


def deny_download(response, label):
    expect(response, 404, label)
    assert response.content == b"", f"{label} returned content"


def setup(client, proxy):
    with database() as conn:
        flags = conn.execute(
            "SELECT public, file_size_limit, allowed_mime_types FROM storage.buckets WHERE id=%s", (BUCKET,),
        ).fetchone()
        assert flags == (False, 4 * 1024**2, ["application/pdf"]), "Unexpected local materials bucket configuration"
        assert conn.execute("SELECT count(*) FROM auth.users").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM storage.objects").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM public.contents").fetchone() == (0,)
        for label, _, user, _ in USERS:
            conn.execute("INSERT INTO auth.users(id) VALUES (%s)", (user,))
            conn.execute(
                """INSERT INTO contents(owner_id,id,title,source_type,raw_text,status)
                    VALUES (%s,%s,%s,'pdf',%s,'ready')""",
                (user, CONTENT[user], f"Synthetic lesson {label}", f"Synthetic axis lesson {label}."),
            )
    sessions = []
    with transport() as remote:
        login_route = "/auth/v1/token?grant_type=password"
        wrong = remote.post(login_route, json={"email": USERS[0][1], "password": "wrong"})
        assert expect(wrong, 400, "Wrong password").content == b""
        for label, email, user, _ in USERS:
            login = remote.post(login_route, json={"email": email, "password": PASSWORDS[email]})
            session = expect(login, 200, f"Account {label} password login").json()
            assert session["user"]["id"] == user, f"Account {label} identity mismatch"
            auth = {"Authorization": f"Bearer {session['access_token']}"}
            identity = remote.get("/auth/v1/user", headers=auth)
            assert expect(identity, 200, f"Account {label} user endpoint").json()["id"] == user
            sessions.append({**proxy, **auth})
            data = pdf(f"Synthetic private PDF {label}")
            DIGESTS[user] = sha256(data).hexdigest()
            seed = remote.post(
                storage_path(NAMES[user]), headers={**ADMIN, "Content-Type": "application/pdf"}, content=data,
            )
            expect(seed, 201, f"Account {label} PDF fixture setup")
            print(f"Account {label} fixture PDF: {len(data)} bytes, SHA-256 {DIGESTS[user]}")
    assert len(set(DIGESTS.values())) == 2
    expect(client.get("/ready", headers=proxy), 200, "Proxy readiness")
    print("Local Auth: A and B password login returned distinct expected identities. Wrong password returned 400.")
    return tuple(sessions)


def row_isolation(client, remote, label, auth, other_auth, user, other):
    owner_path = f"/contents/{CONTENT[user]}"
    own = expect(client.get(owner_path, headers=auth), 200, f"{label} owner lesson").json()
    assert own["id"] == CONTENT[user] and own["status"] == "ready"
    listing = expect(client.get("/contents", headers=auth), 200, f"{label} lesson list").json()
    assert [row["id"] for row in listing["contents"]] == [CONTENT[user]]
    expect(client.get(f"/contents/{CONTENT[other]}", headers=auth), 404, f"{label} foreign lesson")
    rest = "/rest/v1/contents"
    own_query, other_query = f"{rest}?id=eq.{CONTENT[user]}", f"{rest}?id=eq.{CONTENT[other]}"
    before = expect(remote.get(other_query, headers=other_auth), 200, "Owner read before RLS checks").json()
    assert len(before) == 1 and before[0]["owner_id"] == other
    observed = expect(remote.get(own_query, headers=auth), 200, "PostgREST owner lesson").json()
    assert len(observed) == 1 and observed[0]["owner_id"] == user
    rest_list = expect(remote.get(rest, headers=auth), 200, f"{label} PostgREST list").json()
    assert [row["id"] for row in rest_list] == [CONTENT[user]]
    assert expect(remote.get(other_query, headers=auth), 200, "PostgREST foreign read").json() == []

    def unchanged():
        owner = expect(remote.get(other_query, headers=other_auth), 200, "Owner read after RLS check").json()
        assert owner == before, "A foreign check changed the owner's lesson"

    unchanged()
    representation = {**auth, "Prefer": "return=representation"}
    updated = remote.patch(other_query, headers=representation, json={"title": "Unexpected change"})
    assert expect(updated, 200, "PostgREST foreign update").json() == []
    unchanged()
    deleted = remote.delete(other_query, headers=representation)
    assert expect(deleted, 200, "PostgREST foreign delete").json() == []
    unchanged()
    forged = str(uuid4())
    inserted = remote.post(rest, headers=representation, json={
        "id": forged, "owner_id": other, "title": "Unexpected insert", "source_type": "pdf", "raw_text": "Synthetic",
    })
    expect(inserted, 403, "PostgREST foreign insert")
    unchanged()
    readback = remote.get(f"{rest}?id=eq.{forged}", headers=other_auth)
    assert expect(readback, 200, "Read back forged insert as owner").json() == []


def storage_isolation(remote, auth, other_auth, user, other):
    download(remote, auth, user)
    for barred in (other_auth, {}):
        deny_download(remote.get(storage_path(NAMES[user]), headers=barred), "Private PDF read")
        sign = remote.post(f"{STORAGE}/sign/{BUCKET}/{NAMES[user]}", headers=barred, json={"expiresIn": 60})
        deny_download(sign, "Private signed URL")
    deny_download(remote.get(f"{STORAGE}/public/{BUCKET}/{NAMES[user]}"), "Public PDF read")
    signed = remote.post(f"{STORAGE}/sign/{BUCKET}/{NAMES[user]}", headers=auth, json={"expiresIn": 60})
    link = expect(signed, 200, "Owner signed URL control").json()["signedURL"]
    signed_pdf = expect(remote.get(link), 200, "Owner signed PDF control")
    assert sha256(signed_pdf.content).hexdigest() == DIGESTS[user]
    assert list_objects(remote, auth) == [NAMES[user]]
    assert list_objects(remote, auth, f"{other}/") == []
    assert list_objects(remote, {}) == []
    replacement = pdf("Attempted replacement")
    mime = {**auth, "Content-Type": "application/pdf"}
    for target, owner in ((user, auth), (other, other_auth)):
        fresh = f"{target}/{CONTENT[target]}/extra.pdf"
        added = remote.post(storage_path(fresh), headers=mime, content=replacement)
        expect(added, 403, "Direct PDF creation")
        deny_download(remote.get(storage_path(fresh), headers=owner), "Read back PDF creation")
        for method in ("PUT", "DELETE"):
            write = remote.request(method, storage_path(NAMES[target]), headers=mime,
                                   content=replacement if method == "PUT" else None)
            assert write.status_code in (403, 404), f"Direct PDF {method} returned {write.status_code}"
            download(remote, owner, target)
    assert list_objects(remote, ADMIN) == sorted(NAMES.values()), "Unexpected Storage object names"


def exercise(client, proxy, a, b):
    for label, auth, status in (
        ("missing", proxy, 401),
        ("invalid", {**proxy, "Authorization": "Bearer invalid"}, 401),
        ("expired", {**proxy, **headers(USER_A, -10)}, 401),
        ("anonymous", {**proxy, **headers(USER_A, guest=True)}, 401),
        ("direct", {"Authorization": a["Authorization"]}, 403),
    ):
        expect(client.get("/contents", headers=auth), status, f"{label} account access")
    print("FastAPI: missing, invalid, expired and anonymous sessions returned 401. Direct bearer returned 403.")
    with transport() as remote:
        for label, auth, peer, user, other in (("A", a, b, USER_A, USER_B), ("B", b, a, USER_B, USER_A)):
            row_isolation(client, remote, label, auth, peer, user, other)
            storage_isolation(remote, auth, peer, user, other)
            print(f"Account {label}: own lesson and PDF matched. Foreign reads, signed URLs and writes were denied.")
    print("Local Storage: both PDF digests matched after attempted writes. Public and anonymous reads returned no bytes.")


def finish(client, proxy, a, b):
    with transport() as remote:
        download(remote, a, USER_A)
        expect(client.delete(f"/contents/{CONTENT[USER_A]}", headers=a), 200, "Remove A parent")
        expect(client.get(f"/contents/{CONTENT[USER_A]}", headers=a), 404, "Read back A parent deletion")
        assert list_objects(remote, ADMIN) == sorted(NAMES.values()), "Fixture metadata changed when parent was removed"
        deny_download(remote.get(storage_path(NAMES[USER_A]), headers=a), "Removed parent PDF")
        download(remote, b, USER_B)
        old_a = a.copy()
        logout = "/auth/v1/logout?scope=local"
        expect(remote.post(logout, headers=a), 204, "A signs out")
        a.pop("Authorization")
        expect(client.get("/contents", headers=a), 401, "A session cleared")
        expect(client.get(f"/contents/{CONTENT[USER_B]}", headers=b), 200, "B survives A logout")
        expect(client.get("/contents", headers=old_a), 200, "A bearer before simulated expiry")
        Gateway.clock = 301
        try:
            expect(client.get("/contents", headers=old_a), 401, "A original bearer after simulated expiry")
            expect(remote.post(logout, headers=b), 204, "B signs out")
            b.pop("Authorization")
            expect(client.get("/contents", headers=b), 401, "B session cleared")
        finally:
            Gateway.clock = 0
        assert Gateway.signed_out == {USER_A, USER_B}
        for name in NAMES.values():
            expect(remote.delete(storage_path(name), headers=ADMIN), 204, "Remove seeded PDF")
            deny_download(remote.get(storage_path(name), headers=ADMIN), "Read back PDF cleanup")
        assert list_objects(remote, ADMIN) == [] and not Gateway.files
    with database() as conn:
        assert conn.execute("SELECT id::text FROM public.contents ORDER BY id").fetchall() == [(CONTENT[USER_B],)]
        for user in (USER_A, USER_B):
            conn.execute("DELETE FROM public.contents WHERE owner_id=%s AND id=%s", (user, CONTENT[user]))
            conn.execute("DELETE FROM auth.users WHERE id=%s", (user,))
    with database() as conn:
        for table in ("auth.users", "public.contents", "public.study_versions", "storage.objects"):
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,), f"Cleanup left rows in {table}"
    Gateway.links.clear()
    print("Parent removal hid A's PDF while B's remained readable.")
    print("Both synthetic clients cleared their bearer. A's old bearer returned 401 after simulated expiry.")
    print("Local cleanup confirmed no fixture users, lessons, versions or Storage objects remained.")
