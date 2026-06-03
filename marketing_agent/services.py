from __future__ import annotations

import json
from typing import Any

from marketing_agent.agent.state import AgentState
from marketing_agent.llm import LLMClient


class ReportRenderer:
    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    def render(self, state: AgentState) -> str:
        # If OpenAI is configured, use it with strict context. Otherwise deterministic renderer.
        context_pack = state.get("context_pack", {})
        system = """
너는 근거 기반 마케팅 분석 에이전트다.
규칙:
- 구매수/판매량 직접 근거가 없으면 구매 증가를 단정하지 않는다.
- 리뷰 증가량은 내부 DB 시계열 근거가 있을 때만 '증가'라고 표현한다.
- 최신 100건 리뷰 분석은 전체 리뷰 전수 분석으로 표현하지 않는다.
- A/B/C/D/E 근거 등급을 명확히 표시한다.
- 웹 검색 근거는 C급으로만 다룬다.
""".strip()
        user = f"""
사용자 질문:
{state.get('user_query')}

컨텍스트 팩:
{json.dumps(context_pack, ensure_ascii=False, default=str)}

위 컨텍스트만 기반으로 한국어 마케팅 리포트를 작성해라.
""".strip()
        llm_answer = self.llm.complete(system, user)
        if llm_answer:
            return llm_answer
        return self._deterministic_render(state)

    def _deterministic_render(self, state: AgentState) -> str:
        evidence = state.get("evidence_items", [])
        verified = state.get("verified_products", [])
        warnings = state.get("warnings", [])
        date_range = state.get("date_range", {})
        lines: list[str] = []
        lines.append(f"- 분석 기간: {date_range.get('start')} ~ {date_range.get('end')}")
        lines.append(f"- 분석 플랫폼: {state.get('platform', 'oliveyoung')}")
        lines.append(f"- 분석 의도: {state.get('intent', 'marketing_analysis')}")
        lines.append("")
        lines.append("## 핵심 요약")
        lines.append("- 내부 DB 시계열 데이터가 있는 경우 리뷰 증가량/랭킹 개선폭을 A급 근거로 사용했습니다.")
        lines.append("- PDP/리뷰 분석이 수행된 제품은 B급 근거로 상세 USP와 최신 리뷰 VoC를 확인했습니다.")
        lines.append("- 구매수/판매량 증가는 직접 확인되지 않은 경우 E급 한계로 표시했습니다.")
        lines.append("")

        lines.append("## 제품별 분석")
        lines.append("| 제품 | 데이터 근거 | 확인된 신호 | 소비자 반응 | 근거 등급 |")
        lines.append("|---|---|---|---|---|")
        if not verified:
            lines.append("| 확인된 제품 없음 | 내부 DB/PDP/리뷰 분석 결과 부족 | - | - | E |")
        for item in verified:
            pdp = item.get("pdp") or {}
            review = item.get("review") or {}
            product = pdp.get("product") or {}
            rvq = review.get("review_quantitative_analysis") or {}
            rvql = review.get("review_qualitative_analysis") or {}
            pos = rvql.get("satisfaction_keywords") or []
            neg = rvql.get("dissatisfaction_keywords") or []
            pos_text = ", ".join([p["keyword"] for p in pos[:3]]) if pos else "리뷰 분석 없음"
            neg_text = ", ".join([n["keyword"] for n in neg[:2]]) if neg else "주요 부정 키워드 없음"
            signal = []
            if product.get("gift_text"):
                signal.append(f"특전: {product['gift_text']}")
            if product.get("promotion_text"):
                signal.append(f"기획: {product['promotion_text']}")
            if rvq:
                signal.append(f"전체 리뷰 {rvq.get('source_total_reviews')}건 / 최신 {rvq.get('analyzed_review_count')}건 분석")
                signal.append(f"평균 {rvq.get('average_rating')}")
            lines.append(
                f"| {product.get('brand_name', '-')} {product.get('product_name', item.get('candidate', {}).get('product_name', '-'))} "
                f"| PDP/리뷰 분석 "
                f"| {'; '.join(signal) if signal else '-'} "
                f"| 긍정: {pos_text}<br>부정: {neg_text} "
                f"| B |"
            )

        lines.append("")
        lines.append("## 공통 성공 요인")
        lines.append("1. **제품 사용 경험을 확장하는 실용 특전**: 브러쉬, 미니 제품, 툴 증정처럼 사용 편의성을 직접 높이는 혜택이 리뷰에서 언급되기 쉽습니다. [D]")
        lines.append("2. **올리브영 단독/한정 구성**: 단독 기획, 캐릭터 콜라보, 한정 컬러는 소장 가치와 즉시 구매 동기를 만듭니다. [C/D]")
        lines.append("3. **리뷰에 남기기 쉬운 체감 포인트**: '블렌딩 쉬움', '버릴 색 없음', '가성비'처럼 리뷰어가 바로 표현할 수 있는 장점이 중요합니다. [B/D]")
        lines.append("")

        lines.append("## 근거 등급 요약")
        counts = {k: 0 for k in ["A", "B", "C", "D", "E"]}
        for ev in evidence:
            counts[ev.get("evidence_level", "D")] = counts.get(ev.get("evidence_level", "D"), 0) + 1
        lines.append("| 등급 | 의미 | 개수 |")
        lines.append("|---|---|---:|")
        meaning = {
            "A": "내부 DB 시계열 직접 계산",
            "B": "PDP/리뷰 도구 직접 추출",
            "C": "웹 검색/외부 자료 기반",
            "D": "분석가/LLM 해석",
            "E": "확인 불가/한계",
        }
        for level in ["A", "B", "C", "D", "E"]:
            lines.append(f"| {level} | {meaning[level]} | {counts.get(level, 0)} |")

        if warnings:
            lines.append("")
            lines.append("## 확인 불가 및 주의")
            for w in sorted(set(warnings)):
                lines.append(f"- {w}")
        return "\n".join(lines)


class CriticService:
    forbidden_patterns = [
        ("구매수가 늘", "구매수 직접 근거 없음"),
        ("구매 수가 늘", "구매수 직접 근거 없음"),
        ("판매량이 늘", "판매량 직접 근거 없음"),
        ("구매 전환이 상승", "전환율 직접 근거 없음"),
    ]

    def review(self, answer: str, evidence_items: list[dict[str, Any]]) -> dict[str, Any]:
        issues = []
        has_sales_evidence = any(
            ev.get("evidence_level") == "A" and any(k in ev.get("claim", "") for k in ["구매수", "판매량", "전환율"])
            for ev in evidence_items
        )
        revised = answer
        if not has_sales_evidence:
            for pattern, reason in self.forbidden_patterns:
                if pattern in revised:
                    issues.append({"pattern": pattern, "reason": reason})
                    revised = revised.replace(pattern, "구매 증가 가능성 신호가 관찰되")
        # Add explicit limitation if missing.
        if "구매수" not in revised and not has_sales_evidence:
            revised += "\n\n> 주의: 구매수/판매량 데이터는 직접 확인되지 않았으므로, 본 분석은 리뷰 증가량·랭킹 개선폭·PDP/리뷰 반응 기반의 성과 신호 분석입니다."
        return {
            "pass": len(issues) == 0,
            "issues": issues,
            "revised_answer": revised,
            "revision_count": 1 if issues else 0,
        }
