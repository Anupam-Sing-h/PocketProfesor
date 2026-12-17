"""Build from public dependencies, then supply application files only to an isolated run."""

from io import BytesIO
from pathlib import Path
import re
import subprocess
import tarfile

here = Path(__file__).resolve().parent
root = here.parents[1]
docker = ["docker", "--context", "desktop-linux"]


def archive(files: dict[str, Path]) -> bytes:
    buf = BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, path in files.items():
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise ValueError(f"Unexpected file: {name}")
            data = path.read_bytes().replace(b"\r\n", b"\n")
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, BytesIO(data))
    return buf.getvalue()


build = archive({
    "Dockerfile": here / "Dockerfile",
    "pyproject.toml": root / "backend/pyproject.toml",
    "uv.lock": root / "backend/uv.lock",
})
image = subprocess.run(
    [*docker, "build", "--platform=linux/amd64", "--quiet", "-"],
    input=build, stdout=subprocess.PIPE, check=True,
).stdout.decode().strip()
if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
    raise RuntimeError("Docker did not return a local image ID")
print("Local rehearsal image", image, flush=True)

files = {name: here / name for name in (
    "api_check.py", "study_check.py", "rehearse.sh", "fixture.sql", "check.sql", "fingerprint.sql", "expected.txt",
)}
for name in ("config.toml", "migrations/20261216140828_local_legacy_baseline.sql", "catalog.sql"):
    files["supabase/" + name] = here.parent / name
for migration in (here.parent / "migrations").glob("20261217*.sql"):
    files[migration.name] = migration
tracked = subprocess.check_output(
    ["git", "ls-files", "-z", "--", "backend/app/*.py"], cwd=root
).decode().split("\0")
for path in filter(None, tracked):
    files[path.removeprefix("backend/")] = root / path

subprocess.run(
    [*docker, "run", "--rm", "-i", "--network=none", "--cap-drop=ALL", "--label=pp0.rehearsal=local",
     "--security-opt=no-new-privileges", "--platform=linux/amd64", image],
    input=archive(files), check=True, timeout=180,
)
