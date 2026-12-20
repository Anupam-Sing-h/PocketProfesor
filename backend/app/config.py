import os
import re
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

STAGING_DATABASES = {
    "postgresql://api_meter@/pp_stage?host=/work",
    "postgresql://api_meter@127.0.0.1:55432/pp_stage",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_mode: Literal["local", "synthetic-staging"] = "local"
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
    frontend_url: str = "http://localhost:3000"
    embedding_model: str = "models/gemini-embedding-001"
    llm_model: str = "gemini-3.5-flash-lite"

    @property
    def synthetic(self) -> bool:
        return self.app_mode == "synthetic-staging"

    @property
    def pdf_mib(self) -> int:
        return (self.staging_pdf_mib or 4) if self.synthetic else 20

    @model_validator(mode="after")
    def check_profile(self):
        if os.getenv("RENDER") or os.getenv("VERCEL"):
            raise ValueError("Hosted operation is not enabled")
        secret = self.staging_proxy_secret.get_secret_value()
        database = self.usage_database_url.get_secret_value()
        if not self.synthetic:
            if (secret or self.staging_pdf_mib is not None or database in STAGING_DATABASES
                    or self.supabase_url == "http://127.0.0.1:55431"):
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
        if (self.supabase_url != "http://127.0.0.1:55431" or self.supabase_anon_key != "synthetic"
                or self.frontend_url != "http://127.0.0.1:3001"
                or database not in STAGING_DATABASES):
            raise ValueError("Staging requires the isolated local services")
        return self


settings = Settings()
