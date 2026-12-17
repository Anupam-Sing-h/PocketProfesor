from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="allow")

    gemini_api_key: str = ""
    supabase_url: str = ""
    supabase_service_key: str = ""
    frontend_url: str = "http://localhost:3000"
    embedding_model: str = "models/gemini-embedding-001"
    llm_model: str = "gemini-3.5-flash-lite"
    youtube_cookies: str = ""

settings = Settings()
