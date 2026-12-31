import os
import re
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlencode

from psycopg import ProgrammingError
from psycopg.conninfo import conninfo_to_dict
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

STAGING_DATABASES = {
    "postgresql://api_meter@/pp_stage?host=/work",
    "postgresql://api_meter@127.0.0.1:55432/pp_stage",
}
HOSTED_SUPABASE_REF = "siyqanefdrhjfzrptqrp"
HOSTED_SUPABASE_ORIGIN = f"https://{HOSTED_SUPABASE_REF}.supabase.co"
HOSTED_FRONTEND_ORIGIN = "https://pocketprofessor-staging.vercel.app"
HOSTED_RENDER_ORIGIN = "https://pocketprofessor-staging-api.onrender.com"
HOSTED_RENDER_SERVICE = "srv-dcldj361egvs73clgkl0"
HOSTED_METER = {
    "host": "aws-0-ap-southeast-1.pooler.supabase.com",
    "port": "5432",
    "dbname": "postgres",
    "user": f"api_meter.{HOSTED_SUPABASE_REF}",
    "sslmode": "verify-full",
}
HOSTED_METER_CA = Path(__file__).with_name("staging-meter-ca.crt")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_mode: Literal["local", "synthetic-staging", "hosted-staging"] = "local"
    staging_proxy_secret: SecretStr = SecretStr("")
    staging_pdf_mib: int | None = None
    gemini_api_key: str = ""
    google_api_key: SecretStr = SecretStr("")
    google_genai_use_vertexai: bool = False
    supabase_service_key: SecretStr = SecretStr("")
    supabase_service_role_key: SecretStr = SecretStr("")
    youtube_cookies: SecretStr = SecretStr("")
    supabase_url: str = ""
    supabase_anon_key: str = ""
    usage_database_url: SecretStr = SecretStr("")
    provider_work_paused: bool = False
    provider_spend_cap_usd_nanos: int | None = Field(default=None, ge=0, le=2**63 - 1)
    frontend_url: str = "http://localhost:3000"
    embedding_model: str = "models/gemini-embedding-001"
    llm_model: str = "gemini-3.5-flash-lite"

    @property
    def synthetic(self) -> bool:
        return self.app_mode in {"synthetic-staging", "hosted-staging"}

    @property
    def pdf_mib(self) -> int:
        return (self.staging_pdf_mib or 4) if self.synthetic else 20

    @model_validator(mode="after")
    def check_profile(self):
        if self.provider_spend_cap_usd_nanos is not None and self.google_genai_use_vertexai:
            raise ValueError("The spending cap prices the Gemini Developer API only")
        hosted = self.app_mode == "hosted-staging"
        if os.getenv("VERCEL") or bool(os.getenv("RENDER")) != hosted:
            raise ValueError("App mode does not match the hosting environment")
        secret = self.staging_proxy_secret.get_secret_value()
        database = self.usage_database_url.get_secret_value()
        if not self.synthetic:
            if (secret or self.staging_pdf_mib is not None or database in STAGING_DATABASES
                    or self.supabase_url in {"http://127.0.0.1:55431", HOSTED_SUPABASE_ORIGIN}
                    or self.frontend_url == HOSTED_FRONTEND_ORIGIN):
                raise ValueError("Staging requires explicit synthetic mode")
            return self
        if not re.fullmatch("[0-9a-f]{64}", secret) or len(set(secret)) < 8:
            raise ValueError("A random 32-byte staging proxy secret is required")
        if self.staging_pdf_mib is not None and not 1 <= self.staging_pdf_mib <= 4:
            raise ValueError("Staging PDFs must be limited to 1 through 4 MiB")
        if any((self.gemini_api_key, self.google_api_key, self.google_genai_use_vertexai,
                self.supabase_service_key, self.supabase_service_role_key, self.youtube_cookies)):
            raise ValueError("Remove live provider and privileged credentials")
        if any(os.getenv(name) for name in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS")):
            raise ValueError("Remove PostgreSQL connection overrides")
        if hosted:
            return self.check_hosted_profile(database)
        if (self.supabase_url != "http://127.0.0.1:55431" or self.supabase_anon_key != "synthetic"
                or self.frontend_url != "http://127.0.0.1:3001"
                or database not in STAGING_DATABASES):
            raise ValueError("Staging requires the isolated local services")
        return self

    def check_hosted_profile(self, database: str):
        request_caps = (
            os.getenv("USAGE_USER_DAILY_REQUESTS"),
            os.getenv("USAGE_GLOBAL_DAILY_REQUESTS"),
        )
        if (
            os.getenv("RENDER_SERVICE_ID") != HOSTED_RENDER_SERVICE
            or os.getenv("RENDER_EXTERNAL_URL") != HOSTED_RENDER_ORIGIN
            or self.frontend_url != HOSTED_FRONTEND_ORIGIN
            or self.supabase_url != HOSTED_SUPABASE_ORIGIN
            or not re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+", self.supabase_anon_key)
            or request_caps not in {("1", "2"), ("2", "2"), ("20", "20")}
            or any(key.startswith("PG") for key in os.environ)
            or os.getenv("SSLKEYLOGFILE")
            or not HOSTED_METER_CA.is_file()
        ):
            raise ValueError("Hosted staging requires the approved services and TLS settings")
        try:
            options = conninfo_to_dict(database)
        except (ProgrammingError, ValueError):
            raise ValueError("Invalid staging meter connection") from None
        if (
            set(options) - HOSTED_METER.keys() - {"password", "sslrootcert", "connect_timeout"}
            or not options.get("password")
            or any(options.get(key) != value for key, value in HOSTED_METER.items())
        ):
            raise ValueError("Hosted staging requires the restricted session pooler")
        password = quote(options["password"], safe="")
        tls = urlencode(
            {"sslmode": "verify-full", "sslrootcert": str(HOSTED_METER_CA), "gssencmode": "disable"},
            quote_via=quote,
        )
        self.usage_database_url = SecretStr(
            f"postgresql://{HOSTED_METER['user']}:{password}@{HOSTED_METER['host']}:5432/postgres?{tls}"
        )
        return self


settings = Settings()
