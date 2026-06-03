from __future__ import annotations

from marketing_agent.agent.state import AgentState


def route_after_commerce(state: AgentState) -> str:
    candidates = state.get("candidate_products") or []
    errors = state.get("tool_errors") or []
    # If DB produced candidates, go directly to metrics and deep dive.
    if candidates:
        return "metrics"
    # If no candidates or DB failed, use external discovery before deep dive.
    if errors:
        return "web_search"
    return "web_search"


def route_after_critic(state: AgentState) -> str:
    critique = state.get("critique") or {}
    if critique.get("pass") is False and critique.get("revision_count", 0) < 1:
        return "synthesize"
    return "persist_final"
