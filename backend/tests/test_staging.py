import secrets

import pytest
from psycopg.conninfo import conninfo_to_dict
from pydantic import ValidationError

from app.config import (
    HOSTED_FRONTEND_ORIGIN,
    HOSTED_METER,
    HOSTED_METER_CA,
    HOSTED_RENDER_ORIGIN,
    HOSTED_RENDER_SERVICE,
    HOSTED_SUPABASE_ORIGIN,
    Settings,
)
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


@pytest.fixture
def hosted_profile(profile, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("RENDER_SERVICE_ID", HOSTED_RENDER_SERVICE)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", HOSTED_RENDER_ORIGIN)
    monkeypatch.setenv("USAGE_USER_DAILY_REQUESTS", "1")
    monkeypatch.setenv("USAGE_GLOBAL_DAILY_REQUESTS", "2")
    return {
        **profile,
        "app_mode": "hosted-staging",
        "supabase_url": HOSTED_SUPABASE_ORIGIN,
        "frontend_url": HOSTED_FRONTEND_ORIGIN,
        "supabase_anon_key": "sb_publishable_fixture",
        "usage_database_url": (
            f"postgresql://{HOSTED_METER['user']}:fixture-password"
            f"@{HOSTED_METER['host']}:5432/postgres?sslmode=verify-full"
        ),
    }


def test_hosted_profile_pins_tls_and_synthetic_mode(hosted_profile):
    hosted_profile["usage_database_url"] += "&sslrootcert=unused&connect_timeout=10"
    config = Settings(**hosted_profile)
    options = conninfo_to_dict(config.usage_database_url.get_secret_value())
    assert config.synthetic and config.pdf_mib == 4
    assert {key: options[key] for key in HOSTED_METER} == HOSTED_METER
    assert options["sslrootcert"] == str(HOSTED_METER_CA)
    assert options["gssencmode"] == "disable"


@pytest.mark.parametrize("name,value", [
    ("RENDER", ""), ("RENDER_SERVICE_ID", "srv-other"), ("RENDER_EXTERNAL_URL", "https://other.onrender.com"),
    ("VERCEL", "1"), ("PGSSLMODE", "disable"), ("SSLKEYLOGFILE", "tls.log"),
    ("USAGE_USER_DAILY_REQUESTS", "80"), ("USAGE_GLOBAL_DAILY_REQUESTS", ""),
])
def test_hosted_profile_rejects_other_hosts_and_environment_overrides(hosted_profile, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings(**hosted_profile)


@pytest.mark.parametrize("old,new", [
    ("verify-full", "require"), (":5432/", ":6543/"), ("api_meter.", "postgres."),
    ("verify-full", "verify-full&hostaddr=127.0.0.1"), ("verify-full", "verify-full&gssencmode=prefer"),
])
def test_hosted_profile_rejects_wrong_meter_destinations(hosted_profile, old, new):
    hosted_profile["usage_database_url"] = hosted_profile["usage_database_url"].replace(old, new)
    with pytest.raises(ValidationError) as error:
        Settings(**hosted_profile)
    assert "fixture-password" not in str(error.value)


def test_deterministic_embeddings_count_batches():
    models = SyntheticModels()
    first = models.embed_content(contents=["x", "y"]).embeddings
    assert first[0].values == models.embed_content(contents="x").embeddings[0].values
    assert len(first[0].values) == 768
    assert first[0].values != first[1].values
    assert models.counts() == {"embedding": 2}
