"""Run an explicit live transcript check with an approved YouTube URL."""

import argparse
import asyncio

from fastapi import HTTPException


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="YouTube URL approved for this check")
    parser.add_argument("--live", action="store_true", required=True, help="Enable provider requests")
    args = parser.parse_args()

    from app.services.youtube_service import get_transcript

    try:
        result = asyncio.run(get_transcript(args.url))
    except HTTPException as error:
        parser.exit(1, f"Transcript check failed (HTTP {error.status_code}).\n")
    except Exception as error:
        parser.exit(1, f"Transcript check failed ({type(error).__name__}).\n")
    print(f"Transcript fetched ({len(result['transcript_text'])} characters).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
