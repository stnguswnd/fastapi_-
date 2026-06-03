from __future__ import annotations

import uuid
from typing import Any

from langgraph.graph import END, START, StateGraph

from marketing_agent.agent.nodes import (
    commerce_node,
    context_pack_node,
    critic_node,
    deep_dive_node,
    evidence_guard_node,
    intent_node,
    load_memory_node,
    metrics_node,
    persist_final_node,
    planner_node,
    start_run_node,
    synthesize_node,
    web_search_node,
)
from marketing_agent.agent.routing import route_after_commerce, route_after_critic
from marketing_agent.agent.state import AgentState
from marketing_agent.db import create_all


def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("start_run", start_run_node)
    graph.add_node("load_memory", load_memory_node)
    graph.add_node("intent", intent_node)
    graph.add_node("planner", planner_node)
    graph.add_node("commerce", commerce_node)
    graph.add_node("web_search", web_search_node)
    graph.add_node("metrics", metrics_node)
    graph.add_node("deep_dive", deep_dive_node)
    graph.add_node("evidence_guard", evidence_guard_node)
    graph.add_node("context_pack", context_pack_node)
    graph.add_node("synthesize", synthesize_node)
    graph.add_node("critic", critic_node)
    graph.add_node("persist_final", persist_final_node)

    graph.add_edge(START, "start_run")
    graph.add_edge("start_run", "load_memory")
    graph.add_edge("load_memory", "intent")
    graph.add_edge("intent", "planner")
    graph.add_edge("planner", "commerce")

    graph.add_conditional_edges(
        "commerce",
        route_after_commerce,
        {
            "metrics": "metrics",
            "web_search": "web_search",
        },
    )
    graph.add_edge("web_search", "metrics")
    graph.add_edge("metrics", "deep_dive")
    graph.add_edge("deep_dive", "evidence_guard")
    graph.add_edge("evidence_guard", "context_pack")
    graph.add_edge("context_pack", "synthesize")
    graph.add_edge("synthesize", "critic")
    graph.add_conditional_edges(
        "critic",
        route_after_critic,
        {
            "synthesize": "synthesize",
            "persist_final": "persist_final",
        },
    )
    graph.add_edge("persist_final", END)
    return graph.compile()


_APP = None


def get_graph():
    global _APP
    if _APP is None:
        create_all()
        _APP = build_graph()
    return _APP


def run_agent(
    query: str,
    *,
    session_id: str | None = None,
    user_id: str | None = None,
    project_id: str | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    session_id = session_id or f"session_{uuid.uuid4().hex[:10]}"
    request_id = request_id or f"req_{uuid.uuid4().hex[:12]}"
    state: AgentState = {
        "user_query": query,
        "session_id": session_id,
        "user_id": user_id,
        "project_id": project_id,
        "request_id": request_id,
    }
    config = {"configurable": {"thread_id": session_id}}
    return get_graph().invoke(state, config=config)
