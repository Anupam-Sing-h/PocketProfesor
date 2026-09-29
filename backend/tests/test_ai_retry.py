"""Retry policy for generate_structured_json: only transient failures are retried."""
import asyncio

import httpx
import pytest
from google.genai import errors as genai_errors

from app.services import ai_service


def _api_error(code: int) -> genai_errors.APIError:
    cls = genai_errors.ClientError if code < 500 else genai_errors.ServerError
    response = httpx.Response(code, json={"error": {"code": code, "message": "x", "status": "X"}})
    return cls(code, response)


class _Resp:
    def __init__(self, text):
        self.text = text


class FakeModels:
    """Plays back a script of outcomes: exceptions are raised, strings returned as text."""

    def __init__(self, script):
        self.script, self.calls = list(script), 0

    def generate_content(self, **_kwargs):
        self.calls += 1
        outcome = self.script.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return _Resp(outcome)


@pytest.fixture
def fake_models(monkeypatch):
    def install(script):
        models = FakeModels(script)
        monkeypatch.setattr(ai_service, "client", type("C", (), {"models": models})())
        return models

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(ai_service.asyncio, "sleep", no_sleep)
    return install


def _run():
    return asyncio.run(ai_service.generate_structured_json("sys", "user"))


@pytest.mark.parametrize("code", [400, 403, 404])
def test_client_errors_are_not_retried(fake_models, code):
    models = fake_models([_api_error(code), '{"ok": true}'])
    with pytest.raises(genai_errors.APIError):
        _run()
    assert models.calls == 1


@pytest.mark.parametrize("code", [429, 500, 503])
def test_transient_errors_are_retried(fake_models, code):
    models = fake_models([_api_error(code), '{"ok": true}'])
    assert _run() == {"ok": True}
    assert models.calls == 2


def test_network_errors_are_retried(fake_models):
    models = fake_models([httpx.ConnectError("boom"), '{"ok": true}'])
    assert _run() == {"ok": True}
    assert models.calls == 2


def test_gives_up_after_max_retries(fake_models):
    models = fake_models([_api_error(503)] * 3)
    with pytest.raises(genai_errors.ServerError):
        _run()
    assert models.calls == 3


def test_json_wrapped_in_text_is_extracted(fake_models):
    fake_models(['Here you go: {"ok": true} hope that helps'])
    assert _run() == {"ok": True}


def test_invalid_json_is_retried_then_fails(fake_models):
    models = fake_models(["not json", "still not json", "nope"])
    with pytest.raises(ValueError):
        _run()
    assert models.calls == 3


def _quota_error(quota_id: str, retry_delay: str = "17s") -> genai_errors.ClientError:
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota", "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaMetric": "generate_content_free_tier_requests", "quotaId": quota_id}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry_delay},
    ]}}
    return genai_errors.ClientError(429, httpx.Response(429, json=body))


def test_per_minute_quota_waits_for_server_hint(fake_models, monkeypatch):
    slept = []

    async def record_sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(ai_service.asyncio, "sleep", record_sleep)
    models = fake_models([_quota_error("GenerateRequestsPerMinutePerProjectPerModel-FreeTier"), '{"ok": 1}'])
    assert _run() == {"ok": 1}
    assert models.calls == 2
    assert slept == [17.0]


def test_per_day_quota_is_not_retried(fake_models):
    models = fake_models([_quota_error("GenerateRequestsPerDayPerProjectPerModel-FreeTier"), '{"ok": 1}'])
    with pytest.raises(genai_errors.ClientError):
        _run()
    assert models.calls == 1


def test_translation_batch_retries_transient_error(fake_models, monkeypatch):
    # Small batches -> several calls; the 2nd batch hits a 503 once.
    monkeypatch.setattr(ai_service, "TRANSLATION_BATCH_CHARS", 4000)
    text = "यह एक वाक्य है। " * 600
    batches = ai_service._split_for_translation(text, 4000)
    assert len(batches) > 1 and "".join(batches) == text
    script = ["part"] + [_api_error(503)] + ["part"] * (len(batches) - 1)
    models = fake_models(script)
    out = asyncio.run(ai_service.translate_text(text, source_lang="hi"))
    assert out == " ".join(["part"] * len(batches))
    assert models.calls == len(batches) + 1


def test_long_transcript_needs_few_calls(fake_models):
    # A ~26k-char transcript (like the failing JWT video) must fit the tiny
    # free-tier daily quota: 2 calls, not 7.
    text = "यह एक वाक्य है। " * 1650
    models = fake_models(["part"] * 10)
    asyncio.run(ai_service.translate_text(text, source_lang="hi"))
    assert models.calls == 2


def test_translation_empty_response_fails_clearly(fake_models):
    fake_models([""])
    with pytest.raises(ValueError, match="empty translation"):
        asyncio.run(ai_service.translate_text("नमस्ते", source_lang="hi"))
