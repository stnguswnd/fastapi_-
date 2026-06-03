from __future__ import annotations

from fastapi import FastAPI

from marketing_agent.api.middleware import RequestTracingMiddleware
from marketing_agent.api.routers import analyze, health, memory
from marketing_agent.config import get_settings
from marketing_agent.db import create_all
from marketing_agent.tracing import configure_logging


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    create_all()
    app = FastAPI(title=settings.app_name, version="0.3.0")
    app.add_middleware(RequestTracingMiddleware)
    app.include_router(health.router)
    app.include_router(analyze.router)
    app.include_router(memory.router)
    return app


app = create_app()
