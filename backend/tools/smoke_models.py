"""Verify both configured Gemini models with synthetic input."""

import argparse

import httpx
from google import genai
from google.genai.errors import APIError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True, help="Enable provider requests")
    parser.parse_args()

    from app.config import settings

    if not settings.gemini_api_key:
        parser.error("Set GEMINI_API_KEY to an authorized staging credential.")

    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        generated = client.models.generate_content(
            model=settings.llm_model,
            contents="Reply with the word ready.",
        )
        if not (generated.text or "").strip():
            parser.exit(1, "The generation model returned an empty response.\n")
        print(f"Generation model responded ({settings.llm_model}).")
        embedded = client.models.embed_content(
            model=settings.embedding_model,
            contents="A synthetic study note.",
        )
        if not embedded.embeddings or len(embedded.embeddings[0].values or []) < 768:
            parser.exit(1, "The embedding model returned fewer than 768 dimensions.\n")
        print(f"Embedding model responded ({settings.embedding_model}).")
    except (APIError, httpx.RequestError) as error:
        parser.exit(1, f"Model check failed ({type(error).__name__}).\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
