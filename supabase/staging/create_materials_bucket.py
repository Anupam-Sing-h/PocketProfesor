"""Provision the private materials bucket after staging DDL is separately approved."""

import argparse
import json
import os
from http.client import HTTPConnection, HTTPSConnection, HTTPException


STAGING_HOST = "siyqanefdrhjfzrptqrp.supabase.co"
MATERIALS_BUCKET = {
    "id": "materials",
    "name": "materials",
    "public": False,
    "file_size_limit": 4 * 1024 * 1024,
    "allowed_mime_types": ["application/pdf"],
}


def ensure_materials(
    connection: HTTPConnection, headers: dict[str, str], *, bucket_path: str
) -> bool:
    def request(method: str, path: str, body: str | None = None) -> tuple[int, bytes]:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        payload = response.read()
        status = response.status
        if status == 400:
            error = json.loads(payload)
            if isinstance(error, dict):
                legacy_code = str(error.get("statusCode"))
                if legacy_code == "404" and (
                    error.get("code") == "NoSuchBucket" or error.get("error") == "Bucket not found"
                ):
                    status = 404
                elif legacy_code == "409" and (
                    error.get("code") in ("BucketAlreadyExists", "ResourceAlreadyExists")
                    or error.get("error") == "Duplicate"
                ):
                    status = 409
        return status, payload

    materials_path = f"{bucket_path}/materials"
    status, payload = request("GET", materials_path)
    created = False
    if status == 404:
        status, _ = request("POST", bucket_path, json.dumps(MATERIALS_BUCKET))
        if status not in (200, 201, 409):
            raise RuntimeError(f"Storage bucket creation returned HTTP {status}")
        created = status in (200, 201)
        status, payload = request("GET", materials_path)
    if status != 200:
        raise RuntimeError(f"Storage bucket verification returned HTTP {status}")
    bucket = json.loads(payload)
    if not isinstance(bucket, dict) or any(
        bucket.get(key) != value for key, value in MATERIALS_BUCKET.items()
    ):
        raise RuntimeError("The existing materials bucket does not match the private PDF-only 4 MiB configuration")
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description=f"Provision materials on {STAGING_HOST}")
    parser.add_argument("--apply", action="store_true", help="Run only after approval for hosted staging")
    if not parser.parse_args().apply:
        parser.error("Hosted bucket provisioning requires --apply and separate approval")
    key = os.environ.get("SUPABASE_STAGING_STORAGE_KEY", "")
    if not key.startswith("sb_secret_"):
        parser.error("Set SUPABASE_STAGING_STORAGE_KEY to a staging Supabase secret key")

    connection = HTTPSConnection(STAGING_HOST, timeout=15)
    try:
        created = ensure_materials(
            connection, {"apikey": key, "Content-Type": "application/json"},
            bucket_path="/storage/v1/bucket",
        )
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    except (OSError, HTTPException, ValueError):
        raise SystemExit("The Storage API request failed. Check staging and rerun to verify the bucket.") from None
    finally:
        connection.close()
    print("Created and verified the private materials bucket." if created else "Verified the existing private materials bucket.")


if __name__ == "__main__":
    main()
