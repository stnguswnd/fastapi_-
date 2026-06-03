from __future__ import annotations

from fastapi import APIRouter

from marketing_agent.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    settings = get_settings()
    return {
        "status": "ok",
        "env": settings.env,
        "database": "sqlite" if settings.is_sqlite else "postgres",
        "web_search_provider": settings.web_search_provider,
        "tracing_provider": settings.tracing_provider,
    }
