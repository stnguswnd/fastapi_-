from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from marketing_agent.agent.routing.planner_rules import build_tasks
from marketing_agent.agent.state import AgentState
from marketing_agent.config import get_settings
from marketing_agent.context import ContextPackBuilder, MemoryStore, persist_evidence_items
from marketing_agent.db import get_session
from marketing_agent.llm import LLMClient
from marketing_agent.services import CriticService, ReportRenderer
from marketing_agent.tools import (
    CommerceDBTool,
    MarketingMetricsTool,
    PDPExtractTool,
    ReviewAnalyzeTool,
    ToolRecorder,
    WebSearchFallbackTool,
    create_agent_run,
    extract_brands_from_query,
    extract_category_from_query,
    finish_agent_run,
)
from marketing_agent.tracing import trace_span


def _append(state: AgentState, key: str, values: list[Any]) -> list[Any]:
    return list(state.get(key, [])) + values


def start_run_node(state: AgentState) -> dict[str, Any]:
    with get_session() as session:
        run = create_agent_run(
            session,
            query=state["user_query"],
            request_id=state.get("request_id"),
            session_id=state.get("session_id"),
            user_id=state.get("user_id"),
        )
        return {
            "agent_run_id": run.id,
            "platform": "oliveyoung",
            "tool_results": [],
            "tool_errors": [],
            "candidate_products": [],
            "verified_products": [],
            "evidence_items": [],
            "warnings": [],
        }


def load_memory_node(state: AgentState) -> dict[str, Any]:
    with trace_span(
        "node.load_memory",
        request_id=state.get("request_id"),
        session_id=state.get("session_id"),
        user_id=state.get("user_id"),
        agent_run_id=state.get("agent_run_id"),
        node="load_memory",
    ):
        with get_session() as session:
            memories = MemoryStore(session).search(
                query=state["user_query"],
                user_id=state.get("user_id"),
                project_id=state.get("project_id"),
                limit=5,
            )
        return {"memories": memories}


def intent_node(state: AgentState) -> dict[str, Any]:
    query = state["user_query"].strip()
    brands = extract_brands_from_query(query)
    category = extract_category_from_query(query)
    today = datetime.utcnow().date()
    start = today - timedelta(days=90)
    intent = "marketing_analysis"
    if any(k in query for k in ["특전", "기획", "증정", "오특"]):
        intent = "promotion_analysis"
    if any(k in query for k in ["리뷰", "VoC", "소비자"]):
        intent = "review_promotion_analysis"
    return {
        "normalized_query": query,
        "intent": intent,
        "brands": brands,
        "category": category,
        "date_range": {"start": start.isoformat(), "end": today.isoformat()},
    }


def planner_node(state: AgentState) -> dict[str, Any]:
    tasks = build_tasks(state["normalized_query"])
    strategy = "db_first_then_deep_dive"
    return {"tasks": tasks, "selected_strategy": strategy}


def commerce_node(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    with trace_span(
        "node.commerce_db",
        request_id=state.get("request_id"),
        session_id=state.get("session_id"),
        user_id=state.get("user_id"),
        agent_run_id=state.get("agent_run_id"),
        node="commerce_db",
    ):
        with get_session() as session:
            recorder = ToolRecorder(session, state.get("agent_run_id"), state.get("request_id"))
            start = datetime.fromisoformat(state["date_range"]["start"])
            end = datetime.fromisoformat(state["date_range"]["end"])

            def run():
                return CommerceDBTool(session).query_category_signals(
                    platform=state.get("platform", "oliveyoung"),
                    category_large=state.get("category"),
                    start_date=start,
                    end_date=end,
                    top_k=settings.top_k_products,
                )

            result = recorder.record(tool_name="commerce_db_query", input_payload={"query": state["user_query"]}, fn=run)
            updates: dict[str, Any] = {"tool_results": _append(state, "tool_results", [result])}
            if result.get("status") == "success":
                candidates = result.get("rows", [])
                updates["candidate_products"] = _append(state, "candidate_products", candidates)
                ev = []
                for row in candidates:
                    if row.get("review_delta") is not None:
                        ev.append(
                            {
                                "claim": f"{row['brand_name']} {row['product_name']}의 분석 기간 리뷰 증가량은 {row['review_delta']}건입니다.",
                                "evidence_level": "A",
                                "source_tool": "commerce_db_query",
                                "raw_value": row,
                            }
                        )
                    if row.get("rank_improvement") is not None:
                        ev.append(
                            {
                                "claim": f"{row['brand_name']} {row['product_name']}의 랭킹 개선폭은 {row['rank_improvement']}계단입니다.",
                                "evidence_level": "A",
                                "source_tool": "commerce_db_query",
                                "raw_value": row,
                            }
                        )
                updates["evidence_items"] = _append(state, "evidence_items", ev)
            else:
                updates["tool_errors"] = _append(state, "tool_errors", [result])
                updates["warnings"] = _append(state, "warnings", ["내부 커머스 DB 후보 탐색이 실패하여 웹 검색 fallback을 사용할 수 있습니다."])
            return updates


def web_search_node(state: AgentState) -> dict[str, Any]:
    with trace_span(
        "node.web_search",
        request_id=state.get("request_id"),
        session_id=state.get("session_id"),
        user_id=state.get("user_id"),
        agent_run_id=state.get("agent_run_id"),
        node="web_search",
    ):
        with get_session() as session:
            recorder = ToolRecorder(session, state.get("agent_run_id"), state.get("request_id"))

            def run():
                return WebSearchFallbackTool().search(query=state["user_query"], max_results=5)

            result = recorder.record(tool_name="web_search", input_payload={"query": state["user_query"]}, fn=run)

        # Static extraction of likely products from external discovery. In production, use LLM/entity extraction.
        existing = state.get("candidate_products") or []
        fallback_candidates = []
        if not existing:
            # These names are seeded in local demo. If real DB has matching products, deep dive will verify them.
            fallback_candidates = [
                {"brand_name": "웨이크메이크", "product_name": "소프트 블러링 아이 팔레트", "source": "web_search"},
                {"brand_name": "퓌", "product_name": "립앤치크 블러리 푸딩팟", "source": "web_search"},
                {"brand_name": "롬앤", "product_name": "더 쥬시 래스팅 틴트", "source": "web_search"},
            ]
        ev = [
            {
                "claim": "외부 검색을 통해 후보 제품과 기획전 사례를 보완했습니다. 단, 웹 검색 근거는 내부 DB 계산값보다 낮은 신뢰도로 처리합니다.",
                "evidence_level": "C",
                "source_tool": "web_search",
                "raw_value": {"query": state["user_query"], "result_count": len(result.get("results", []))},
            }
        ]
        return {
            "tool_results": _append(state, "tool_results", [result]),
            "candidate_products": _append(state, "candidate_products", fallback_candidates),
            "evidence_items": _append(state, "evidence_items", ev),
            "warnings": _append(state, "warnings", ["웹 검색 기반 후보는 C급 근거로만 사용됩니다."] if fallback_candidates else []),
        }


def metrics_node(state: AgentState) -> dict[str, Any]:
    with trace_span(
        "node.metrics",
        request_id=state.get("request_id"),
        session_id=state.get("session_id"),
        user_id=state.get("user_id"),
        agent_run_id=state.get("agent_run_id"),
        node="metrics",
    ):
        with get_session() as session:
            recorder = ToolRecorder(session, state.get("agent_run_id"), state.get("request_id"))

            def run():
                return MarketingMetricsTool(session).get_brand_activity(
                    brand_names=state.get("brands") or None,
                    platform=state.get("platform", "oliveyoung"),
                )

            result = recorder.record(tool_name="marketing_activity_metrics", input_payload={"brands": state.get("brands")}, fn=run)
            ev = []
            if result.get("status") == "success":
                ev.append(
                    {
                        "claim": f"브랜드 활동 지표가 계산되었습니다: {result.get('summary')}",
                        "evidence_level": "A",
                        "source_tool": "marketing_activity_metrics",
                        "raw_value": result.get("methods", {}),
                    }
                )
            return {"tool_results": _append(state, "tool_results", [result]), "evidence_items": _append(state, "evidence_items", ev)}


def deep_dive_node(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    with trace_span(
        "node.deep_dive",
        request_id=state.get("request_id"),
        session_id=state.get("session_id"),
        user_id=state.get("user_id"),
        agent_run_id=state.get("agent_run_id"),
        node="deep_dive",
    ):
        candidates = state.get("candidate_products") or []
        # De-duplicate by product name.
        seen = set()
        unique = []
        for c in candidates:
            key = c.get("product_name")
            if key and key not in seen:
                seen.add(key)
                unique.append(c)
        unique = unique[: settings.top_k_products]

        verified = []
        tool_results = []
        tool_errors = []
        evidence = []
        warnings = []

        with get_session() as session:
            recorder = ToolRecorder(session, state.get("agent_run_id"), state.get("request_id"))
            for cand in unique:
                product_name = cand.get("product_name")
                if not product_name:
                    continue

                pdp_result = recorder.record(
                    tool_name="pdp_extract",
                    input_payload={"product_name": product_name},
                    fn=lambda product_name=product_name: PDPExtractTool(session).extract(product_name=product_name),
                )
                tool_results.append(pdp_result)
                if pdp_result.get("status") != "success":
                    tool_errors.append(pdp_result)
                    warnings.append(f"{product_name} PDP 추출 실패")
                    continue

                review_result = recorder.record(
                    tool_name="review_analyze",
                    input_payload={"product_name": product_name, "limit": settings.review_analyze_limit},
                    fn=lambda product_name=product_name: ReviewAnalyzeTool(session).analyze(product_name=product_name, limit=settings.review_analyze_limit),
                )
                tool_results.append(review_result)
                if review_result.get("status") != "success":
                    tool_errors.append(review_result)
                    warnings.append(f"{product_name} 리뷰 분석 실패")

                item = {
                    "candidate": cand,
                    "pdp": pdp_result if pdp_result.get("status") == "success" else None,
                    "review": review_result if review_result.get("status") == "success" else None,
                }
                verified.append(item)

                product = pdp_result.get("product", {})
                if product:
                    evidence.append(
                        {
                            "claim": f"{product.get('brand_name')} {product.get('product_name')}의 PDP에서 가격, USP, 특전 문구를 직접 추출했습니다.",
                            "evidence_level": "B",
                            "source_tool": "pdp_extract",
                            "raw_value": product,
                        }
                    )
                rvq = review_result.get("review_quantitative_analysis") if review_result.get("status") == "success" else None
                if rvq:
                    evidence.append(
                        {
                            "claim": f"{product.get('brand_name')} {product.get('product_name')}은 전체 리뷰 {rvq['source_total_reviews']}건 중 최신 {rvq['analyzed_review_count']}건을 분석했습니다.",
                            "evidence_level": "B",
                            "source_tool": "review_analyze",
                            "raw_value": rvq,
                        }
                    )

        return {
            "verified_products": _append(state, "verified_products", verified),
            "tool_results": _append(state, "tool_results", tool_results),
            "tool_errors": _append(state, "tool_errors", tool_errors),
            "evidence_items": _append(state, "evidence_items", evidence),
            "warnings": _append(state, "warnings", warnings),
        }


def evidence_guard_node(state: AgentState) -> dict[str, Any]:
    evidence = list(state.get("evidence_items") or [])
    warnings = list(state.get("warnings") or [])

    # Hard limitations should always be explicit.
    if not any("구매수" in e.get("claim", "") and e.get("evidence_level") == "A" for e in evidence):
        evidence.append(
            {
                "claim": "구매수 또는 판매량 증가는 현재 데이터에서 직접 확인되지 않았습니다.",
                "evidence_level": "E",
                "source_tool": "evidence_guard",
                "raw_value": {},
            }
        )
        warnings.append("구매수 직접 확인 불가: 리뷰 증가량/랭킹 개선폭/리뷰 반응을 대체 신호로 사용합니다.")
    return {"evidence_items": evidence, "warnings": warnings}


def context_pack_node(state: AgentState) -> dict[str, Any]:
    settings = get_settings()
    pack = ContextPackBuilder(settings.context_token_budget).build(
        user_query=state["user_query"],
        evidence_items=state.get("evidence_items", []),
        tool_results=state.get("tool_results", []),
        memories=state.get("memories", []),
        warnings=state.get("warnings", []),
    )
    return {"context_pack": pack}


def synthesize_node(state: AgentState) -> dict[str, Any]:
    renderer = ReportRenderer(LLMClient())
    draft = renderer.render(state)
    return {"draft_answer": draft}


def critic_node(state: AgentState) -> dict[str, Any]:
    critic = CriticService()
    result = critic.review(state.get("draft_answer", ""), state.get("evidence_items", []))
    answer = result.get("revised_answer") or state.get("draft_answer", "")
    return {"critique": result, "final_answer": answer}


def persist_final_node(state: AgentState) -> dict[str, Any]:
    with get_session() as session:
        persist_evidence_items(session, state.get("agent_run_id"), state.get("evidence_items", []))
        finish_agent_run(
            session,
            state.get("agent_run_id"),
            status="success",
            final_answer=state.get("final_answer"),
            warnings=state.get("warnings", []),
        )
    return {}
