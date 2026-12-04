"""Application settings loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the ChatWithPDF backend."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ChatWithPDF API"
    app_version: str = "0.2.0"
    environment: str = "development"

    # Groq LLM
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_temperature: float = 0.2
    groq_max_tokens: int = 2048

    # Database & Redis
    database_url: str = "postgresql+asyncpg://chatwithpdf:chatwithpdf@localhost:5432/chatwithpdf"
    redis_url: str = "redis://localhost:6379/0"

    # RAG & Embeddings
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimensions: int = 384
    chunk_size: int = 1500
    chunk_overlap: int = 200
    top_k: int = 3

    # Upload & Rate limits
    max_upload_mb: int = 25
    ocr_space_api_key: str = "helloworld"
    rate_limit_requests: int = 30
    rate_limit_window_seconds: int = 60

    # CORS
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://localhost:3001"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
