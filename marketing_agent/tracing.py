from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from marketing_agent.config import get_settings

logger = logging.getLogger("marketing_agent.trace")


def configure_logging() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


class LangfuseClientWrapper:
    """Optional Langfuse wrapper. Safe no-op when langfuse is not configured."""

    def __init__(self) -> None:
        self.client = None
        settings = get_settings()
        if settings.tracing_provider != "langfuse":
            return
        if not (settings.langfuse_public_key and settings.langfuse_secret_key):
            logger.warning("TRACING_PROVIDER=langfuse but LANGFUSE keys are missing. Falling back to logs.")
            return
        try:
            from langfuse import Langfuse

            self.client = Langfuse(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key,
                host=settings.langfuse_host,
            )
        except Exception as exc:  # pragma: no cover - optional dependency
            logger.warning("Failed to initialize Langfuse: %s", exc)
            self.client = None

    def span(self, **kwargs: Any):
        if self.client is None:
            return None
        try:
            return self.client.span(**kwargs)
        except Exception:
            logger.exception("Failed to create Langfuse span")
            return None


_LANGFUSE = None


def get_langfuse() -> LangfuseClientWrapper:
    global _LANGFUSE
    if _LANGFUSE is None:
        _LANGFUSE = LangfuseClientWrapper()
    return _LANGFUSE


@contextmanager
def trace_span(
    name: str,
    *,
    request_id: str | None = None,
    session_id: str | None = None,
    user_id: str | None = None,
    agent_run_id: str | None = None,
    node: str | None = None,
    tool: str | None = None,
    **metadata: Any,
) -> Iterator[dict[str, Any]]:
    span_id = f"span_{uuid.uuid4().hex[:12]}"
    started = time.perf_counter()
    started_at = datetime.utcnow().isoformat()
    payload: dict[str, Any] = {
        "span_id": span_id,
        "name": name,
        "request_id": request_id,
        "session_id": session_id,
        "user_id": user_id,
        "agent_run_id": agent_run_id,
        "node": node,
        "tool": tool,
        "metadata": metadata,
        "started_at": started_at,
    }

    logger.info("span_started %s", json.dumps(payload, ensure_ascii=False, default=str))
    lf_span = get_langfuse().span(name=name, metadata=payload)

    try:
        yield payload
    except Exception as exc:
        payload["error"] = {"type": type(exc).__name__, "message": str(exc)}
        logger.exception("span_failed %s", json.dumps(payload, ensure_ascii=False, default=str))
        if lf_span is not None:
            try:
                lf_span.update(level="ERROR", status_message=str(exc))
            except Exception:
                pass
        raise
    finally:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        payload["elapsed_ms"] = elapsed_ms
        logger.info("span_finished %s", json.dumps(payload, ensure_ascii=False, default=str))
        if lf_span is not None:
            try:
                lf_span.end(metadata={"elapsed_ms": elapsed_ms})
            except Exception:
                pass
