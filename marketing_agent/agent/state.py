from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    request_id: str | None
    session_id: str | None
    user_id: str | None
    project_id: str | None
    agent_run_id: str | None

    user_query: str
    normalized_query: str
    intent: str
    platform: str
    category: str | None
    brands: list[str]
    date_range: dict[str, str | None]

    tasks: list[dict[str, Any]]
    selected_strategy: str

    memories: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    tool_errors: list[dict[str, Any]]
    candidate_products: list[dict[str, Any]]
    verified_products: list[dict[str, Any]]

    evidence_items: list[dict[str, Any]]
    context_pack: dict[str, Any]
    warnings: list[str]

    draft_answer: str
    final_answer: str
    critique: dict[str, Any]
