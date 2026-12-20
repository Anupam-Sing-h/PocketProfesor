import secrets

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.services.synthetic import SyntheticModels


@pytest.fixture
def profile():
    return dict(
        app_mode="synthetic-staging",
        staging_proxy_secret=secrets.token_hex(32),
        supabase_url="http://127.0.0.1:55431",
        frontend_url="http://127.0.0.1:3001",
        usage_database_url="postgresql://api_meter@/pp_stage?host=/work",
        supabase_anon_key="synthetic",
        gemini_api_key="",
        google_api_key="",
    )


@pytest.mark.parametrize("field,value", [
    ("app_mode", "local"), ("app_mode", "staging"), ("staging_proxy_secret", ""),
    ("staging_proxy_secret", "0" * 64), ("supabase_anon_key", " "),
    ("gemini_api_key", "live"), ("google_api_key", "live"), ("google_genai_use_vertexai", True),
    ("supabase_service_key", "live"), ("supabase_service_role_key", "live"), ("youtube_cookies", "live"),
    ("supabase_url", "https://production.invalid"), ("frontend_url", "https://production.invalid"),
    ("usage_database_url", "postgresql://api_meter@127.0.0.1:55432/pp_stage?host=production.invalid"),
    ("usage_database_url", "postgresql://postgres@/pp_stage?host=/work"),
    ("staging_pdf_mib", 5), ("staging_pdf_mib", 0),
])
def test_staging_rejects_unsafe_inputs(profile, field, value):
    profile[field] = value
    with pytest.raises(ValidationError) as error:
        Settings(**profile)
    if field != "staging_proxy_secret":
        assert profile["staging_proxy_secret"] not in str(error.value)


def test_profile_limits(profile):
    assert Settings().pdf_mib == 20
    assert Settings(**profile).pdf_mib == 4
    assert Settings(**profile, staging_pdf_mib=2).pdf_mib == 2


@pytest.mark.parametrize("name", ["PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "VERCEL", "RENDER"])
def test_connection_overrides_and_hosted_markers_fail_closed(profile, monkeypatch, name):
    monkeypatch.setenv(name, "unexpected")
    with pytest.raises(ValidationError):
        Settings(**profile)


def test_deterministic_embeddings_count_batches():
    models = SyntheticModels()
    first = models.embed_content(contents=["x", "y"]).embeddings
    assert first[0].values == models.embed_content(contents="x").embeddings[0].values
    assert len(first[0].values) == 768
    assert first[0].values != first[1].values
    assert models.counts() == {"embedding": 2}
