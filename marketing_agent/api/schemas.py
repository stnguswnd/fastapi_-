from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    query: str = Field(..., min_length=1)
    session_id: str | None = None
    user_id: str | None = None
    project_id: str | None = None


class AnalyzeResponse(BaseModel):
    request_id: str
    session_id: str | None = None
    agent_run_id: str | None = None
    answer: str
    evidence_items: list[dict[str, Any]] = []
    warnings: list[str] = []
    critique: dict[str, Any] = {}


class MemoryCreateRequest(BaseModel):
    user_id: str | None = None
    project_id: str | None = None
    memory_type: str = "preference"
    content: str
    importance: int = 1
    source: str | None = None
    metadata: dict[str, Any] = {}


class MemorySearchRequest(BaseModel):
    query: str
    user_id: str | None = None
    project_id: str | None = None
    limit: int = 5


class MemoryResponse(BaseModel):
    items: list[dict[str, Any]]
