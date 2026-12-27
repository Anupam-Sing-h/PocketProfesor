"""Fail-closed boundaries for the separately authorized staging run."""

import hashlib
import ipaddress
import json
import re
import socket
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlencode

import httpx
from psycopg.conninfo import conninfo_to_dict, make_conninfo

REF = "siyqanefdrhjfzrptqrp"
PROJECT = "pocketprofessor-staging"
HOST = REF + ".supabase.co"
ORIGIN = "https://" + HOST
POOL = "aws-0-ap-southeast-1.pooler.supabase.com"
ROOT = Path(__file__).resolve().parent.parent.parent
CA = ROOT / ".proof/staging-step2-supabase-ca.crt"
CA_HASH = "700723581420dd1ac98fd7e9ac529f0ef210eadcaf87fc868a3ad7d114c2f3b7"
APPROVAL = ["--execute", PROJECT, "--fixtures-and-cleanup", "--confirmed-free-capacity"]


def require(condition):
    if not condition:
        raise RuntimeError("Staging safety check failed")


def authorize(args, env, now):
    require(args == APPROVAL and __debug__ and sys.flags.isolated)
    allowed = {"SUPABASE_STAGING_PUBLISHABLE_KEY", "SUPABASE_STAGING_METER_DSN", "SUPABASE_STAGING_STORAGE_KEY"}
    require(
        not any(
            k.startswith(("PG", "RENDER", "VERCEL", "SUPABASE_", "GOOGLE_", "GEMINI_"))
            or k in {"YOUTUBE_COOKIES", "SSLKEYLOGFILE", "USAGE_DATABASE_URL", "APP_MODE"}
            for k in set(env) - allowed
        )
    )
    require(not Path(".env").exists() and not Path("/.dockerenv").exists())
    receipt = json.loads(env["PP_STAGING_PREFLIGHT"])
    check_receipt(receipt, now)


def check_receipt(receipt, now):
    # The local controller cannot determine billing, Auth configuration or
    # exclusive use from a publishable API key. Require a fresh operator readback.
    stamp = receipt["checked_at"]
    require(type(stamp) is int and 0 <= now - stamp <= 300 and now % 86400 < 86400 - 900)
    require(
        receipt["ref"] == REF
        and receipt["plan"] == "free"
        and receipt["pooler"] == POOL
        and receipt["jwt_seconds"] == 3600
        and receipt["migrations"] == [
            "20261218000000", "20261220000000", "20261221201123", "20261226145500", "20261227143000",
        ]
    )
    for gate in (
        "free_capacity_with_cleanup",
        "no_billable_overages",
        "exclusive_window",
        "signup_disabled",
        "anonymous_disabled",
        "private_schemas_hidden",
        "owner_policies_verified",
        "direct_material_reads_disabled",
        "no_external_hooks",
    ):
        require(receipt[gate] is True)


def meter_dsn(raw):
    opts = conninfo_to_dict(raw)
    require(
        set(opts) <= {"dbname", "user", "password", "host", "port", "sslmode", "sslrootcert", "connect_timeout"}
    )
    require(
        opts.get("user") == "api_meter." + REF
        and opts.get("host") == POOL
        and opts.get("port") == "5432"
        and opts.get("dbname") == "postgres"
        and opts.get("sslmode") == "verify-full"
        and bool(opts.get("password"))
    )
    require(hashlib.sha256(CA.read_bytes()).hexdigest() == CA_HASH)
    # Rebuild instead of passing through libpq options or an untrusted CA path.
    query = urlencode(
        {"sslmode": "verify-full", "sslrootcert": str(CA), "connect_timeout": 4, "gssencmode": "disable"},
        quote_via=quote,
    )
    password = quote(opts["password"], safe="")
    return f"postgresql://api_meter.{REF}:{password}@{POOL}:5432/postgres?{query}"


@dataclass(frozen=True, repr=False)
class Target:
    key: str
    dsn: str
    deadline: float

    def validate(self):
        require(re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+", self.key))
        opts = conninfo_to_dict(self.dsn)
        require(opts.pop("gssencmode") == "disable")
        require(self.dsn == meter_dsn(make_conninfo(**opts)))
        require(0 < self.deadline - time.monotonic() <= 900)


class Budget:
    """Reserve the last three minutes and a separate request allowance for teardown."""

    def __init__(self, deadline):
        self.deadline = deadline
        self.remaining = 220
        self.cleanup = False

    def begin_cleanup(self):
        require(not self.cleanup)
        self.cleanup = True
        self.remaining = 48

    def check(self):
        require(time.monotonic() < self.deadline - (0 if self.cleanup else 180))

    def request(self, req):
        self.check()
        url = req.url
        require(
            url.scheme == "https"
            and url.host == HOST
            and url.port in (None, 443)
            and not url.userinfo
            and req.headers["host"] == HOST
            and url.path.startswith(("/rest/v1/", "/auth/v1/", "/storage/v1/"))
            and ".." not in url.path
            and self.remaining > 0
        )
        self.remaining -= 1

    async def async_request(self, req):
        self.request(req)


def client(key, budget):
    return httpx.Client(
        base_url=ORIGIN,
        headers={"apikey": key},
        trust_env=False,
        verify=True,
        follow_redirects=False,
        timeout=5,
        event_hooks={"request": [budget.request]},
    )


def lock_network():
    """Constrain Python sockets. Native libpq uses the separately pinned TLS DSN."""
    addresses = set()
    for entry in socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(entry[4][0])
        require(ip.is_global)
        addresses.add(str(ip))
    require(addresses)
    denied = []

    def audit(event, args):
        # Psycopg resolves the session pooler in Python before handing the
        # verified TLS connection to libpq. Never add its IPs to the HTTPS set.
        if event == "socket.getaddrinfo" and args[0] == POOL:
            allowed = args[1] in (5432, "5432") and args[3:] == (socket.SOCK_STREAM, socket.IPPROTO_TCP)
        elif event in {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"}:
            allowed = args[0] in (HOST, HOST.encode(), "127.0.0.1", "::1")
        elif event in {"socket.connect", "socket.sendto"} and isinstance(args[1], tuple):
            host, port = args[1][:2]
            allowed = (host in addresses and port == 443) or host in ("127.0.0.1", "::1")
        else:
            return
        if not allowed:
            denied.append(event)
            raise PermissionError("Non-staging destination")

    sys.addaudithook(audit)
    return lambda: require(not denied)
