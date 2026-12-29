import asyncio
import json
import logging

import httpx
import requests
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.config import settings
from app.services.synthetic import synthetic_client
from app.usage import PROVIDER_TIMEOUT_MS, provider_attempt, token_estimate

logger = logging.getLogger(__name__)

client = synthetic_client if settings.synthetic else genai.Client(
    api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=PROVIDER_TIMEOUT_MS)
) if settings.gemini_api_key else None

# Rate limits and server-side failures are worth retrying; other 4xx errors
# (bad request, auth, unknown model) will fail the same way every time.
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_DELAY_S = 60.0
STRUCTURED_OUTPUT_TOKENS = 8_192
CHAT_OUTPUT_TOKENS = 2_048
TRANSLATION_OUTPUT_TOKENS = 16_384


def _error_details(exc: Exception) -> list[dict]:
    """The google.rpc detail entries (QuotaFailure, RetryInfo, ...) of an API error."""
    body = getattr(exc, "details", None)
    if not isinstance(body, dict):
        return []
    error = body.get("error", body)
    items = error.get("details", []) if isinstance(error, dict) else []
    return [item for item in items if isinstance(item, dict)]


def _is_daily_quota_exhausted(exc: Exception) -> bool:
    """A per-day quota won't recover within any sensible retry window."""
    return any(
        "PerDay" in str(violation.get("quotaId", ""))
        for item in _error_details(exc)
        for violation in item.get("violations", []) or []
    )


def _is_retryable(exc: Exception) -> bool:
    """Return True only for transient failures that a retry can fix."""
    if isinstance(exc, genai_errors.APIError):
        return exc.code in RETRYABLE_STATUS_CODES and not _is_daily_quota_exhausted(exc)
    # Network-level failures (timeouts, dropped connections) are transient.
    return isinstance(
        exc,
        (httpx.TransportError, requests.exceptions.ConnectionError, requests.exceptions.Timeout),
    )


def _retry_delay(exc: Exception, attempt: int) -> float:
    """Seconds to wait: the server's RetryInfo hint (e.g. "17s") if given, else exponential."""
    for item in _error_details(exc):
        hint = item.get("retryDelay")
        if isinstance(hint, str) and hint.endswith("s"):
            try:
                return min(float(hint[:-1]), MAX_RETRY_DELAY_S)
            except ValueError:
                pass
    return float(2 ** (attempt - 1))  # 1s, 2s, 4s...


async def _generate_attempt(*, model: str, contents: str, config: types.GenerateContentConfig):
    estimated = token_estimate(
        config.system_instruction or "", contents, output_tokens=config.max_output_tokens
    )
    async with provider_attempt(estimated, model=model) as record:
        response = client.models.generate_content(model=model, contents=contents, config=config)
        record(getattr(getattr(response, "usage_metadata", None), "total_token_count", None))
    if any(candidate.finish_reason == types.FinishReason.MAX_TOKENS
           for candidate in getattr(response, "candidates", None) or []):
        raise RuntimeError("Model response incomplete")
    return response


async def _generate_content(*, max_retries: int = 3, **kwargs):
    """client.models.generate_content with retries for transient failures only."""
    for attempt in range(1, max_retries + 1):
        try:
            return await _generate_attempt(**kwargs)
        except Exception as exc:
            if not _is_retryable(exc) or attempt == max_retries:
                raise
            delay = _retry_delay(exc, attempt)
            logger.warning(
                "Gemini call failed (%s); retrying in %.0fs (attempt %d/%d)",
                type(exc).__name__, delay, attempt, max_retries,
            )
            await asyncio.sleep(delay)
    raise ValueError("max_retries must be >= 1")


def _parse_json(text: str) -> dict:
    """Parse a JSON object, tolerating stray text around it. Raises ValueError."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}") + 1
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                pass
    raise ValueError("Model response was not valid JSON")


async def generate_structured_json(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
    max_retries: int = 3
) -> dict:
    """Generate structured JSON output from Gemini, retrying only transient failures."""
    for attempt in range(1, max_retries + 1):
        try:
            response = await _generate_attempt(
                model=settings.llm_model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                    response_mime_type="application/json",
                    max_output_tokens=STRUCTURED_OUTPUT_TOKENS,
                )
            )
        except Exception as exc:
            if not _is_retryable(exc) or attempt == max_retries:
                raise
            delay = _retry_delay(exc, attempt)
            logger.warning(
                "Gemini call failed (%s); retrying in %.0fs (attempt %d/%d)",
                type(exc).__name__, delay, attempt, max_retries,
            )
            await asyncio.sleep(delay)
            continue

        try:
            return _parse_json(response.text or "")
        except ValueError:
            if attempt == max_retries:
                raise ValueError(f"Failed to parse JSON after {max_retries} attempts") from None
            logger.warning("Gemini returned invalid JSON; retrying (attempt %d/%d)", attempt, max_retries)
            await asyncio.sleep(1)

    raise ValueError("Failed to generate valid JSON")

async def generate_stream(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7
):
    """Stream text generation from Gemini. Yields text chunks."""
    estimated = token_estimate(system_prompt, user_prompt, output_tokens=CHAT_OUTPUT_TOKENS)
    async with provider_attempt(estimated, model=settings.llm_model) as record:
        response = client.models.generate_content_stream(
            model=settings.llm_model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=temperature,
                max_output_tokens=CHAT_OUTPUT_TOKENS,
            )
        )
        finish_reason = None
        total_tokens = None
        try:
            for chunk in response:
                if chunk.candidates and chunk.candidates[0].finish_reason is not None:
                    finish_reason = chunk.candidates[0].finish_reason
                reported = getattr(getattr(chunk, "usage_metadata", None), "total_token_count", None)
                if reported is not None:
                    total_tokens = reported
                if chunk.text:
                    yield chunk.text
        finally:
            close = getattr(response, "close", None)
            if close is not None:
                close()
        if finish_reason is not None:
            record(total_tokens)
        if finish_reason != types.FinishReason.STOP:
            raise RuntimeError("Model response incomplete")

# The free tier allows very few requests per day (20 for gemini-2.5-flash), so
# batches are large: a 25k-char transcript takes 2 calls instead of 7. 15k chars
# of output is ~4k tokens, far below the model's output limit.
TRANSLATION_BATCH_CHARS = 15000


def _split_for_translation(text: str, batch_chars: int = TRANSLATION_BATCH_CHARS) -> list[str]:
    """Split text into <= batch_chars pieces, preferring sentence boundaries."""
    parts, start = [], 0
    while start < len(text):
        end = min(start + batch_chars, len(text))
        if end < len(text):
            window = text[start:end]
            for sep in ("। ", "? ", "! ", ". ", "\n"):  # '।' is the Devanagari full stop
                cut = window.rfind(sep)
                if cut > batch_chars // 2:  # only break if we're past halfway
                    end = start + cut + len(sep)
                    break
        parts.append(text[start:end])
        start = end
    return parts


async def translate_text(text: str, source_lang: str = "Hindi", target_lang: str = "English") -> str:
    """Translate text with Gemini, batch by batch, retrying transient failures.

    A long transcript needs several calls (e.g. 7 for a 25k-char video), so a
    single rate-limit or 503 used to fail the whole video; each batch now retries.
    """
    batches = _split_for_translation(text, TRANSLATION_BATCH_CHARS)
    logger.info("Translating %d characters in %d batches", len(text), len(batches))

    translated_parts = []
    for i, batch in enumerate(batches, 1):
        prompt = (
            f"Translate the following {source_lang} text to {target_lang}. "
            f"Return ONLY the translated text, nothing else. No explanations, no notes.\n\n{batch}"
        )
        response = await _generate_content(
            model=settings.llm_model,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.1, max_output_tokens=TRANSLATION_OUTPUT_TOKENS),
            max_retries=4,
        )
        if not response.text:
            raise ValueError(f"Gemini returned an empty translation for batch {i}/{len(batches)}")
        translated_parts.append(response.text.strip())

    result = " ".join(translated_parts)
    logger.info("Translation complete: %d chars -> %d chars", len(text), len(result))
    return result

async def summarize_for_context(full_text: str, max_chars: int = 8000) -> str:
    """If content is too long, summarize to fit within context window."""
    if len(full_text) <= max_chars:
        return full_text
    # Take first and last portions + request summary of middle
    return full_text[:max_chars]
