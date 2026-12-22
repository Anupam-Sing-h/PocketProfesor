"""Compare approved and independently observed hosted staging targets offline."""

import argparse
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

MAX_DOCUMENT_BYTES = 64 * 1024
SUPABASE_PINS = {
    "project_ref": "siyqanefdrhjfzrptqrp",
    "api_origin": "https://siyqanefdrhjfzrptqrp.supabase.co",
    "meter_host": "aws-0-ap-southeast-1.pooler.supabase.com",
    "meter_port": 5432,
    "meter_database": "postgres",
    "meter_user": "api_meter.siyqanefdrhjfzrptqrp",
    "meter_sslmode": "verify-full",
}
EXCLUDED_RENDER_SERVICES = {"srv-d6km9avafjfc73ehlu7g", "srv-d5j290h4tr6s73e2ka4g"}
EXCLUDED_VERCEL_PROJECTS = {
    "prj_rmzmjy8c9bxGQ1HiXO1D2BqSeRt0",
    "prj_Yvqieoo3KRTQrX8usJhNMTY5nfNe",
}


class PreflightError(Exception):
    """A fixed diagnostic safe to display."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Supply one --approved path and one --observed path.\n")


def require(condition, diagnostic):
    if not condition:
        raise PreflightError(diagnostic)


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def reject_constant(_value):
    raise ValueError


def read_document(file, label):
    data = file.read(MAX_DOCUMENT_BYTES + 1)
    require(len(data) <= MAX_DOCUMENT_BYTES, f"The {label} document exceeds 64 KiB.")
    try:
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (ValueError, RecursionError):
        raise PreflightError(
            f"The {label} document needs valid JSON with unique fields."
        ) from None


def read_documents(approved, observed):
    try:
        distinct = "Use different files for the approved and observed documents."
        require(approved.resolve() != observed.resolve(), distinct)
        regular = "The approved and observed documents must be readable regular files."
        require(approved.is_file() and observed.is_file(), regular)
        with approved.open("rb") as approved_file, observed.open("rb") as observed_file:
            approved_stat = os.fstat(approved_file.fileno())
            observed_stat = os.fstat(observed_file.fileno())
            require(
                stat.S_ISREG(approved_stat.st_mode)
                and stat.S_ISREG(observed_stat.st_mode),
                regular,
            )
            require(not os.path.samestat(approved_stat, observed_stat), distinct)
            return read_document(approved_file, "approved"), read_document(
                observed_file, "observed"
            )
    except (OSError, RuntimeError, ValueError):
        raise PreflightError(
            "Could not read the approved and observed documents."
        ) from None


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def provider_origin(value, domain):
    dns_label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    return matches(value, rf"https://{dns_label}\.{re.escape(domain)}")


def check_keys(section, keys, label):
    require(
        isinstance(section, dict) and section.keys() == keys,
        f"Invalid fields in {label}.",
    )


def validate(document, label):
    check_keys(
        document, {"revision", "render", "vercel", "supabase"}, f"the {label} document"
    )
    require(
        matches(document["revision"], r"[0-9a-f]{40}"), f"Invalid {label} revision."
    )

    render = document["render"]
    check_keys(
        render,
        {"workspace_id", "service_id", "origin", "plan", "auto_deploy"},
        f"{label} Render",
    )
    service = render["service_id"]
    require(
        matches(service, r"srv-[a-z0-9]+") and service not in EXCLUDED_RENDER_SERVICES,
        f"Invalid {label} Render service ID.",
    )
    require(
        provider_origin(render["origin"], "onrender.com"),
        f"Invalid {label} Render origin.",
    )
    require(
        render["workspace_id"] == "tea-d5j11lre5dus73fidlb0"
        and render["plan"] == "free"
        and render["auto_deploy"] is False,
        f"Invalid {label} Render workspace, plan or auto-deploy setting.",
    )

    vercel = document["vercel"]
    check_keys(
        vercel,
        {"team_id", "project_id", "origins", "plan", "protection"},
        f"{label} Vercel",
    )
    project = vercel["project_id"]
    require(
        matches(project, r"prj_[A-Za-z0-9]+")
        and project not in EXCLUDED_VERCEL_PROJECTS,
        f"Invalid {label} Vercel project ID.",
    )
    origins = vercel["origins"]
    require(
        isinstance(origins, list)
        and origins
        and all(provider_origin(origin, "vercel.app") for origin in origins)
        and len(set(origins)) == len(origins),
        f"Invalid {label} Vercel origins.",
    )
    require(
        vercel["team_id"] == "team_acmVpTqVewdSaXAFPrBlEA9x"
        and vercel["plan"] == "hobby"
        and vercel["protection"] == "all_deployments_vercel_authentication",
        f"Invalid {label} Vercel team, plan or protection setting.",
    )

    supabase = document["supabase"]
    check_keys(supabase, SUPABASE_PINS.keys(), f"{label} Supabase")
    require(
        supabase == SUPABASE_PINS and type(supabase["meter_port"]) is int,
        f"Invalid {label} Supabase target settings.",
    )
    return {**document, "vercel": {**vercel, "origins": sorted(origins)}}


def local_revision():
    checkout = Path(__file__).resolve().parents[1]
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.upper().startswith("GIT_")
    }
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=checkout,
            env=env,
            capture_output=True,
            check=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        raise PreflightError("Could not read the local Git HEAD.") from None
    return result.stdout.rstrip(b"\r\n")


def main():
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--approved", type=Path, action="append", required=True)
    parser.add_argument("--observed", type=Path, action="append", required=True)
    args = parser.parse_args()
    if len(args.approved) != 1 or len(args.observed) != 1:
        parser.error(None)

    try:
        approved, observed = read_documents(args.approved[0], args.observed[0])
        approved = validate(approved, "approved")
        observed = validate(observed, "observed")
        for section in ("revision", "render", "vercel", "supabase"):
            require(
                approved[section] == observed[section],
                f"Target documents differ in {section}.",
            )
        require(
            local_revision() == approved["revision"].encode("ascii"),
            "The reviewed revision differs from the local Git HEAD.",
        )
    except PreflightError as error:
        print(error, file=sys.stderr)
        return 1

    print(
        "Offline preflight passed. The two target documents agree with each other and the local Git HEAD."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
