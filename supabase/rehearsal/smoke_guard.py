"""Fail closed outside the disposable Step 3 container, including in meter workers."""

import os
import sys
from pathlib import Path

_blocked = []


def _audit(event, args):
    if event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
        host = args[0]
    elif event in ("socket.connect", "socket.sendto", "socket.bind") and isinstance(args[1], tuple):
        host = args[1][0]
    else:
        return
    if host not in ("127.0.0.1", b"127.0.0.1", "::1"):
        _blocked.append(event)
        raise PermissionError("Step 3 allows loopback only")


def install():
    if (
        not __debug__
        or Path.cwd() != Path("/work")
        or not Path("/.dockerenv").exists()
        or Path(".env").exists()
        or Path("/var/run/docker.sock").exists()
        or {p.name for p in Path("/sys/class/net").iterdir()} != {"lo"}
        or os.environ.get("PGHOST") != "/work"
        or os.environ.get("PGDATABASE") != "pp_stage"
        or os.environ.get("USAGE_DATABASE_URL") != "postgresql://api_meter@/pp_stage?host=/work"
    ):
        raise RuntimeError("Step 3 requires the isolated pp_stage rehearsal")
    sys.addaudithook(_audit)


def verify():
    if _blocked:
        raise RuntimeError("External network attempt blocked")
