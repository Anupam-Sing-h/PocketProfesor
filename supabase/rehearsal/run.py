"""Build from public dependencies, then supply application files only to an isolated run."""

import json
import os
import re
import subprocess
import sys
import tarfile
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

here = Path(__file__).resolve().parent
root = here.parents[1]
docker = ["docker", "--context", "desktop-linux"]
step3b = sys.argv[1:] == ["--step3b-offline"]
ingestion_trial = sys.argv[1:] == ["--step5-offline"]
reviews = sys.argv[1:] == ["--reviews"]
review_backup = len(sys.argv) == 3 and sys.argv[1] == "--review-backup"
step3 = step3b or ingestion_trial or sys.argv[1:] == ["--step3"]
if not (step3 or reviews or review_backup) and sys.argv[1:] not in ([], ["--staging"], ["--legacy"], ["--migrations"]):
    raise SystemExit("Usage: run.py [--legacy | --staging | --migrations | --step3 | --step3b-offline | --step5-offline | --reviews | --review-backup OUTPUT]")


def archive(files: dict[str, Path | bytes]) -> bytes:
    buf = BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, path in files.items():
            if isinstance(path, Path) and (path.is_symlink() or not path.resolve().is_relative_to(root)):
                raise ValueError(f"Unexpected file: {name}")
            data = (path if isinstance(path, bytes) else path.read_bytes()).replace(b"\r\n", b"\n")
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, BytesIO(data))
    return buf.getvalue()


if sys.argv[1:] == ["--migrations"]:
    files = {name: here / name for name in ("accounts-init.sql", "materials-fixture.sql", "migrations.sh")}
    for migration in sorted((here.parent / "migrations").glob("*.sql")):
        files["supabase/migrations/" + migration.name] = migration
    image = "public.ecr.aws/supabase/postgres:17.12.0.006@sha256:1fe65f6411963e7aee04b9bbf4dbec784879cf179e447ca54b040454bb01e6a7"
    subprocess.run(
        [*docker, "run", "--pull=never", "--rm", "-i", "--network=none", "--cap-drop=ALL",
         "--security-opt=no-new-privileges", "--platform=linux/amd64", "--user=postgres",
         "--label=pp0.rehearsal=local", "--entrypoint=/bin/bash", image,
         "-ec", 'umask 077; cd "$(mktemp -d)"; tar -xf -; exec bash migrations.sh'],
        input=archive(files), check=True, timeout=120,
    )
    sys.exit(0)

if step3 or reviews or review_backup:
    # Only the previously verified local image. Never build, pull or use a remote context.
    docker = ["docker", "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
    image = (
        "sha256:3cf4351ead31eae669cbb78b3cd02b4ac69c9d8e188050ff77bbbd2c57c54699" if reviews or review_backup
        else "sha256:bcb98ad5555f789b5ebdf6ea20f0f1b0169dc530267b5b200571fc08eeaabfb2"
    )
else:
    build = archive({
        "Dockerfile": here / "Dockerfile",
        "pyproject.toml": root / "backend/pyproject.toml",
        "uv.lock": root / "backend/uv.lock",
    })
    image = os.environ.get("REHEARSAL_IMAGE") or subprocess.run(
        [*docker, "build", "--platform=linux/amd64", "--quiet", "-"],
        input=build, stdout=subprocess.PIPE, check=True,
    ).stdout.decode().strip()
if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
    raise RuntimeError("Docker did not return a local image ID")
print("Local rehearsal image", image, flush=True)

if sys.argv[1:] == ["--legacy"]:
    files = {name: here / name for name in (
        "api_check.py", "study_check.py", "rehearse.sh", "fixture.sql", "check.sql", "fingerprint.sql", "expected.txt",
    )}
    files["supabase/catalog.sql"] = here.parent / "catalog.sql"
    for migration in (here.parent / "legacy").glob("*.sql"):
        prefix = "supabase/migrations/" if "baseline" in migration.name else ""
        files[prefix + migration.name] = migration
    historical = "5eb4c49cb870464eae24460b6bc9aa14b54a152b"
    source = subprocess.check_output(["git", "archive", historical, "backend/app"], cwd=root)
    with tarfile.open(fileobj=BytesIO(source)) as tar:
        for entry in tar:
            if entry.isfile() and entry.name.endswith(".py"):
                files[entry.name.removeprefix("backend/")] = tar.extractfile(entry).read()
else:
    files = {
        "rehearse.sh": here / "accounts.sh", "accounts.py": here / "accounts.py",
        "accounts-init.sql": here / "accounts-init.sql", "materials-fixture.sql": here / "materials-fixture.sql",
        "isolation.py": here / "isolation.py", "api_check.py": here / "api_check.py",
        "storage.sql": here / "storage.sql", "replacement.py": here / "replacement.py",
        "ledger.py": here / "ledger.py",
    }
    if sys.argv[1:] == ["--staging"]:
        files["staging.py"] = here / "staging.py"
    if reviews or review_backup:
        for name in ("reviews.py", "review_fixtures.py"):
            files[name] = here / name
        if reviews:
            from review_fixtures import compare_with_fsrs

            files["rehearse.sh"] = here / "reviews.sh"
            files["fsrs-due-times.json"] = json.dumps(compare_with_fsrs()).encode()
        else:
            files["rehearse.sh"] = here / "review_backup.sh"
            files["review_backup.py"] = here / "review_backup.py"
            files["backup.py"] = here.parent / "staging/backup.py"
            files["source-revision.txt"] = subprocess.check_output(["git", "rev-parse", "0bd98bd"], cwd=root)
    if ingestion_trial:
        files["smoke.py"] = here / "ingestion_trial.py"
    elif step3:
        for name in ("smoke.py", "smoke_guard.py", "smoke_ids.py", "smoke_isolation.py", "smoke_meter.py"):
            files[name] = here / name
        if step3b:
            for name in ("managed_guard.py", "managed_backend.py", "managed_data.py", "managed_meter.py",
                         "managed_smoke.py", "offline_gateway.py"):
                files[name] = here.parent / "staging" / name
            files["smoke.py"] = here.parent / "staging" / "offline_smoke.py"
        files["materials-fixture.sql"] = (
            b"ALTER TABLE storage.buckets ADD COLUMN allowed_mime_types text[];\n"
            b"INSERT INTO storage.buckets (id,name,public,file_size_limit,allowed_mime_types) "
            b"VALUES ('materials','materials',false,4194304,ARRAY['application/pdf']);"
        )
    for migration in (here.parent / "migrations").glob("*.sql"):
        files["supabase/migrations/" + migration.name] = migration
    for module in (root / "backend/app").rglob("*.py"):
        files[module.relative_to(root / "backend").as_posix()] = module
files["supabase/config.toml"] = here.parent / "config.toml"

with TemporaryDirectory() if step3 or reviews or review_backup else nullcontext() as config:
    env = None
    if step3 or reviews or review_backup:
        # Prevent Docker client settings from injecting inherited proxy credentials.
        docker.extend(["--config", config])
        env = {key: os.environ[key] for key in ("SystemRoot", "PATH", "TEMP", "TMP") if key in os.environ}
    command = [*docker, "run", "--pull=never", "--rm", "-i", "--network=none", "--cap-drop=ALL",
               "--label=pp0.rehearsal=local", "--security-opt=no-new-privileges", "--platform=linux/amd64", image]
    if review_backup:
        sys.path.insert(0, str(here.parent / "staging"))
        from backup import (
            protect_windows,
            read_encrypted_backup,
            write_encrypted_backup,
        )

        output = Path(sys.argv[2]).resolve()
        if not output.is_relative_to(root / ".proof") or output.exists():
            raise ValueError("Choose a new output folder in the workspace's ignored .proof directory.")
        snapshot = json.loads(subprocess.check_output(command, input=archive(files), timeout=180, env=env))
        receipt = write_encrypted_backup(output, snapshot, [], protect_windows)
        decrypted, _ = read_encrypted_backup(receipt, protect_windows)
        files["review-backup.json"] = json.dumps(decrypted).encode()
        started = monotonic()
        result = json.loads(subprocess.check_output(command, input=archive(files), timeout=180, env=env))
        result.update(encrypted_round_trip=True, recovery_point_utc=snapshot["recovery_point_utc"],
                      restore_seconds=round(monotonic() - started, 3), network="none")
        summary = json.dumps(result, indent=2)
        (output / "result.json").write_text(summary + "\n", encoding="utf-8")
        print(summary)
    else:
        subprocess.run(command, input=archive(files), check=True, timeout=180, env=env)
