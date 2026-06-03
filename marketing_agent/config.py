from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


def _load_env() -> None:
    env_path = Path.cwd() / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    else:
        load_dotenv()


def _normalize_database_url(url: str) -> str:
    # Supabase often gives postgresql://. SQLAlchemy + psycopg3 prefers postgresql+psycopg://.
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "marketing-agent-prod")
    env: str = os.getenv("ENV", "local")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    database_url: str = _normalize_database_url(
        os.getenv("DATABASE_URL", "sqlite:///./data/marketing_agent.sqlite")
    )

    openai_api_key: str | None = os.getenv("OPENAI_API_KEY") or None
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

    web_search_provider: str = os.getenv("WEB_SEARCH_PROVIDER", "static").lower()
    tavily_api_key: str | None = os.getenv("TAVILY_API_KEY") or None

    tracing_provider: str = os.getenv("TRACING_PROVIDER", "log").lower()
    langfuse_public_key: str | None = os.getenv("LANGFUSE_PUBLIC_KEY") or None
    langfuse_secret_key: str | None = os.getenv("LANGFUSE_SECRET_KEY") or None
    langfuse_host: str = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    top_k_products: int = int(os.getenv("TOP_K_PRODUCTS", "5"))
    review_analyze_limit: int = int(os.getenv("REVIEW_ANALYZE_LIMIT", "100"))
    context_token_budget: int = int(os.getenv("CONTEXT_TOKEN_BUDGET", "6000"))

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def has_openai(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def has_tavily(self) -> bool:
        return bool(self.tavily_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_env()
    return Settings()
