from __future__ import annotations


def build_tasks(query: str) -> list[dict]:
    tasks = []
    if any(k in query for k in ["늘", "증가", "급증", "랭킹", "구매", "리뷰수"]):
        tasks.append(
            {
                "task_id": "find_growth_signals",
                "goal": "리뷰 증가량, 랭킹 개선폭, 프로모션 이벤트 기반 후보 제품 탐색",
                "required_data": ["review_delta", "rank_delta", "promotion_events"],
                "preferred_tool": "commerce_db_query",
            }
        )
    if any(k in query for k in ["특전", "기획", "증정", "오특", "단독"]):
        tasks.append(
            {
                "task_id": "analyze_promotions",
                "goal": "특전/기획전/증정품 구조 분석",
                "required_data": ["promotion_events", "pdp"],
                "preferred_tool": "pdp_extract",
            }
        )
    if any(k in query for k in ["리뷰", "소비자", "공통점", "VoC", "반응"]):
        tasks.append(
            {
                "task_id": "review_voc",
                "goal": "최신 리뷰 기반 긍정/부정 VoC와 대표 리뷰 분석",
                "required_data": ["review_analyze"],
                "preferred_tool": "review_analyze",
            }
        )
    tasks.append(
        {
            "task_id": "synthesize",
            "goal": "근거 등급을 포함한 마케팅 리포트 생성",
            "required_data": ["evidence", "context_pack"],
            "preferred_tool": "synthesis",
        }
    )
    return tasks
