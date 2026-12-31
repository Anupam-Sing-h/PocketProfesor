"""Network-isolated managed API fixture for the staging integration rehearsal."""

import json
import sys
import time
from pathlib import Path
from secrets import compare_digest, token_urlsafe
from typing import ClassVar
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rehearsal"))

import jwt
import psycopg
from accounts import secret
from smoke_isolation import Gateway as StorageGateway
from smoke_isolation import database

ISSUER = "https://siyqanefdrhjfzrptqrp.supabase.co/auth/v1"
ADMIN_KEY = "sb_secret_offline"


class Gateway(StorageGateway):
    # Forward the negative schema probes all the way to PostgREST.
    routes: ClassVar[dict] = {
        **StorageGateway.routes,
        "GET": StorageGateway.routes["GET"] | {"/daily_usage", "/work"},
    }
    users: ClassVar[dict] = {}
    refresh_tokens: ClassVar[dict] = {}

    def claims(self):
        scheme, _, token = self.headers.get("Authorization", "").partition(" ")
        if scheme != "Bearer":
            raise jwt.InvalidTokenError()
        return jwt.decode(token, secret, algorithms=["HS256"], audience="authenticated", issuer=ISSUER)

    def admin(self):
        return compare_digest(self.headers.get("apikey", ""), ADMIN_KEY)

    def session(self, user):
        now = int(time.time())
        claims = {
            "sub": user["id"],
            "email": user["email"],
            "role": "authenticated",
            "aud": "authenticated",
            "iss": ISSUER,
            "iat": now,
            "exp": now + 3600,
            "is_anonymous": False,
        }
        refresh = token_urlsafe(32)
        self.refresh_tokens[refresh] = user["id"]
        return {
            "access_token": jwt.encode(claims, secret, algorithm="HS256"),
            "refresh_token": refresh,
            "token_type": "bearer",
            "expires_in": 3600,
            "expires_at": now + 3600,
            "user": self.public_user(user),
        }

    @staticmethod
    def public_user(user):
        return {
            "id": user["id"],
            "email": user["email"],
            "role": "authenticated",
            "aud": "authenticated",
            "is_anonymous": False,
            "email_confirmed_at": "2026-01-01T00:00:00Z",
        }

    def managed_auth(self, path):
        if path.startswith("/auth/v1/admin/users"):
            if not self.admin():
                return self.reply(401)
            user_id = path.removeprefix("/auth/v1/admin/users").strip("/")
            if self.command == "GET" and not user_id:
                return self.reply_json(200, {"users": [self.public_user(u) for u in self.users.values()]})
            if self.command == "POST" and not user_id:
                data = json.loads(self.body())
                email, password = data["email"], data["password"]
                if email in self.users:
                    return self.reply(422)
                user = {"id": str(uuid4()), "email": email, "password": password}
                with database() as conn:
                    conn.execute("INSERT INTO auth.users(id) VALUES (%s)", (user["id"],))
                self.users[email] = user
                return self.reply_json(200, self.public_user(user))
            user = next((u for u in self.users.values() if u["id"] == user_id), None)
            if not user:
                return self.reply(404)
            if self.command == "GET":
                return self.reply_json(200, self.public_user(user))
            if self.command == "DELETE":
                with database() as conn:
                    conn.execute("DELETE FROM auth.users WHERE id=%s", (user_id,))
                del self.users[user["email"]]
                self.revoke(user_id)
                return self.reply_json(200, self.public_user(user))
            return self.reply(404)
        if self.headers.get("apikey") != "synthetic":
            return self.reply(401)
        if path == "/auth/v1/token" and self.command == "POST":
            grant = parse_qs(urlsplit(self.path).query).get("grant_type", [""])[0]
            data = json.loads(self.body())
            if grant == "password":
                user = self.users.get(data.get("email"))
                if not user or not compare_digest(user["password"], data.get("password", "")):
                    return self.reply(400)
            elif grant == "refresh_token":
                user_id = self.refresh_tokens.pop(data.get("refresh_token"), None)
                user = next((u for u in self.users.values() if u["id"] == user_id), None)
                if not user:
                    return self.reply(400)
            else:
                return self.reply(400)
            return self.reply_json(200, self.session(user))
        claims = self.claims()
        user = next((u for u in self.users.values() if u["id"] == claims["sub"]), None)
        if not user:
            return self.reply(401)
        if path == "/auth/v1/user" and self.command == "GET":
            return self.reply_json(200, self.public_user(user))
        if path == "/auth/v1/logout" and self.command == "POST":
            self.revoke(user["id"])
            return self.reply(204)
        return self.reply(404)

    def managed_storage(self, path):
        base = "/storage/v1/object"
        rest = path.removeprefix(base + "/")
        admin = self.admin()
        if admin:
            from smoke_isolation import ADMIN

            for name, value in {"X-Fixture-Setup": ADMIN["X-Fixture-Setup"], "apikey": "synthetic"}.items():
                if name in self.headers:
                    self.headers.replace_header(name, value)
                else:
                    self.headers[name] = value
            if "Authorization" in self.headers:
                del self.headers["Authorization"]
        if rest.startswith("authenticated/"):
            return self.storage(path.replace("/authenticated/", "/", 1))
        if rest == "list/materials" and self.command == "POST":
            data = json.loads(self.body())
            prefix = data.get("prefix", "").rstrip("/")
            claims = self.claims() if self.headers.get("Authorization") else {}
            with database() as conn:
                if not admin:
                    conn.execute("SET LOCAL ROLE authenticated" if claims else "SET LOCAL ROLE anon")
                    conn.execute("SELECT set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
                rows = conn.execute(
                    "SELECT name FROM storage.objects WHERE bucket_id='materials' "
                    "AND starts_with(name, %s) ORDER BY name LIMIT %s",
                    (prefix + "/" if prefix else "", min(int(data.get("limit", 100)), 100)),
                ).fetchall()
            return self.reply_json(200, [{"name": n[len(prefix) + 1 :] if prefix else n} for (n,) in rows])
        if rest == "materials" and self.command == "DELETE":
            names = json.loads(self.body())["prefixes"]
            claims = self.claims() if self.headers.get("Authorization") else {}
            deleted = []
            with database() as conn:
                if not admin:
                    conn.execute("SET LOCAL ROLE authenticated" if claims else "SET LOCAL ROLE anon")
                    conn.execute("SELECT set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
                for name in names:
                    if conn.execute(
                        "DELETE FROM storage.objects WHERE bucket_id='materials' AND name=%s", (name,)
                    ).rowcount:
                        deleted.append(name)
                conn.commit()
            for name in deleted:
                self.files.pop(name, None)
            return self.reply_json(200, [{"name": name} for name in deleted])
        if rest.startswith("sign/materials/") and self.command == "POST":
            name = rest.removeprefix("sign/materials/")
            claims = self.claims() if self.headers.get("Authorization") else {}
            with database() as conn:
                if not admin:
                    conn.execute("SET LOCAL ROLE authenticated" if claims else "SET LOCAL ROLE anon")
                    conn.execute("SELECT set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
                visible = conn.execute(
                    "SELECT 1 FROM storage.objects WHERE bucket_id='materials' AND name=%s", (name,)
                ).fetchone()
            if not visible or name not in self.files:
                return self.reply(404)
            expires = int(json.loads(self.body())["expiresIn"])
            if not 1 <= expires <= 60:
                return self.reply(400)
            token = token_urlsafe(24)
            self.links[token] = (name, time.monotonic() + expires)
            return self.reply_json(200, {"signedURL": f"{base}/sign/materials/{name}?token={token}"})
        if rest.startswith("sign/materials/") and self.command == "GET":
            token = parse_qs(urlsplit(self.path).query).get("token", [""])[0]
            link = self.links.get(token)
            name = rest.removeprefix("sign/materials/")
            if link and link[0] == name and time.monotonic() < link[1] and name in self.files:
                return self.reply(200, self.files[name], "application/pdf")
            return self.reply(404)
        return self.storage(path)

    def revoke(self, user_id):
        for token, owner in list(self.refresh_tokens.items()):
            if owner == user_id:
                del self.refresh_tokens[token]

    def bucket(self, path):
        if not self.admin():
            return self.reply(401)
        with database() as conn:
            if path == "/storage/v1/bucket/materials" and self.command == "GET":
                row = conn.execute(
                    "SELECT id,name,public,file_size_limit,allowed_mime_types "
                    "FROM storage.buckets WHERE id='materials'"
                ).fetchone()
                if not row:
                    return self.reply(404)
                return self.reply_json(
                    200,
                    dict(zip(("id", "name", "public", "file_size_limit", "allowed_mime_types"), row, strict=True)),
                )
        return self.reply(404)

    def dispatch(self):
        path = urlsplit(self.path).path
        try:
            if path.startswith("/auth/v1/"):
                return self.managed_auth(path)
            if path.startswith("/storage/v1/bucket"):
                return self.bucket(path)
            if path.startswith("/storage/v1/object/"):
                return self.managed_storage(path)
        except jwt.InvalidTokenError:
            return self.reply(401)
        except psycopg.errors.InsufficientPrivilege:
            return self.reply(403)
        except (KeyError, ValueError, TypeError):
            return self.reply(400)
        if path.startswith("/rest/v1/"):
            return self.forward()
        return self.reply(404)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = dispatch
