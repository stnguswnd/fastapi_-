from __future__ import annotations

import re
import time
import uuid
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from marketing_agent.config import get_settings
from marketing_agent.models import (
    AgentRun,
    PdpSnapshot,
    PriceSnapshot,
    Product,
    PromotionEvent,
    RankSnapshot,
    Review,
    ReviewCountSnapshot,
    ToolRun,
)


class ToolError(Exception):
    def __init__(self, error_type: str, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.retryable = retryable


class ToolRecorder:
    def __init__(self, session: Session, agent_run_id: str | None, request_id: str | None) -> None:
        self.session = session
        self.agent_run_id = agent_run_id
        self.request_id = request_id

    def record(
        self,
        *,
        tool_name: str,
        input_payload: dict[str, Any],
        fn,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        tool_run = ToolRun(
            agent_run_id=self.agent_run_id,
            request_id=self.request_id,
            tool_name=tool_name,
            input_payload=input_payload,
            status="running",
        )
        self.session.add(tool_run)
        self.session.flush()
        try:
            result = fn()
            tool_run.status = result.get("status", "success")
            tool_run.output_summary = {
                "summary": result.get("summary"),
                "status": result.get("status"),
                "evidence_level": result.get("evidence_level"),
            }
            return result
        except ToolError as exc:
            tool_run.status = "error"
            tool_run.error_type = exc.error_type
            tool_run.error_message = str(exc)
            return {
                "tool": tool_name,
                "status": "error",
                "error_type": exc.error_type,
                "message": str(exc),
                "retryable": exc.retryable,
                "summary": f"{tool_name} failed: {exc.error_type}",
            }
        except Exception as exc:
            tool_run.status = "error"
            tool_run.error_type = type(exc).__name__
            tool_run.error_message = str(exc)
            return {
                "tool": tool_name,
                "status": "error",
                "error_type": type(exc).__name__,
                "message": str(exc),
                "retryable": False,
                "summary": f"{tool_name} failed unexpectedly",
            }
        finally:
            tool_run.ended_at = datetime.utcnow()
            tool_run.elapsed_ms = int((time.perf_counter() - started) * 1000)
            self.session.flush()


def discount_rate(original: int | None, sale: int | None) -> float | None:
    if not original or not sale or original <= 0:
        return None
    return round((original - sale) / original * 100, 2)


class CommerceDBTool:
    """Internal DB analysis tool.

    Produces A-grade evidence when review/rank/price deltas are calculated from snapshots.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def query_category_signals(
        self,
        *,
        platform: str = "oliveyoung",
        category_large: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        top_k: int = 5,
    ) -> dict[str, Any]:
        product_stmt = select(Product).where(Product.platform == platform)
        if category_large:
            product_stmt = product_stmt.where(Product.category_large.ilike(f"%{category_large}%"))
        products = self.session.execute(product_stmt).scalars().all()
        if not products:
            raise ToolError("no_products", "No matching products in internal DB", retryable=False)

        rows = []
        for p in products:
            rc_stmt = select(ReviewCountSnapshot).where(ReviewCountSnapshot.product_id == p.id)
            rk_stmt = select(RankSnapshot).where(RankSnapshot.product_id == p.id)
            pr_stmt = select(PriceSnapshot).where(PriceSnapshot.product_id == p.id)
            if start_date:
                rc_stmt = rc_stmt.where(ReviewCountSnapshot.collected_at >= start_date)
                rk_stmt = rk_stmt.where(RankSnapshot.collected_at >= start_date)
                pr_stmt = pr_stmt.where(PriceSnapshot.collected_at >= start_date)
            if end_date:
                rc_stmt = rc_stmt.where(ReviewCountSnapshot.collected_at <= end_date)
                rk_stmt = rk_stmt.where(RankSnapshot.collected_at <= end_date)
                pr_stmt = pr_stmt.where(PriceSnapshot.collected_at <= end_date)
            review_points = self.session.execute(rc_stmt.order_by(ReviewCountSnapshot.collected_at.asc())).scalars().all()
            rank_points = self.session.execute(rk_stmt.order_by(RankSnapshot.collected_at.asc())).scalars().all()
            price_points = self.session.execute(pr_stmt.order_by(PriceSnapshot.collected_at.asc())).scalars().all()

            if len(review_points) >= 2:
                review_delta = review_points[-1].review_count - review_points[0].review_count
                current_reviews = review_points[-1].review_count
                rating_avg = review_points[-1].rating_avg
            elif len(review_points) == 1:
                review_delta = None
                current_reviews = review_points[-1].review_count
                rating_avg = review_points[-1].rating_avg
            else:
                review_delta = None
                current_reviews = None
                rating_avg = None

            if len(rank_points) >= 2 and rank_points[0].rank_position and rank_points[-1].rank_position:
                rank_improvement = rank_points[0].rank_position - rank_points[-1].rank_position
                current_rank = rank_points[-1].rank_position
            elif len(rank_points) == 1:
                rank_improvement = None
                current_rank = rank_points[-1].rank_position
            else:
                rank_improvement = None
                current_rank = None

            max_discount = None
            if price_points:
                discounts = [pp.discount_rate for pp in price_points if pp.discount_rate is not None]
                max_discount = max(discounts) if discounts else None

            promos = self.session.execute(
                select(PromotionEvent).where(PromotionEvent.product_id == p.id)
            ).scalars().all()
            promo_types = sorted({e.event_type for e in promos})
            gift_items = sorted({g for e in promos for g in (e.gift_items or [])})

            score = (review_delta or 0) + max((rank_improvement or 0), 0) * 10 + len(promos) * 20
            rows.append(
                {
                    "product_id": p.id,
                    "brand_name": p.brand_name,
                    "product_name": p.product_name,
                    "category_large": p.category_large,
                    "current_reviews": current_reviews,
                    "review_delta": review_delta,
                    "rating_avg": rating_avg,
                    "current_rank": current_rank,
                    "rank_improvement": rank_improvement,
                    "max_discount_rate": max_discount,
                    "promotion_types": promo_types,
                    "gift_items": gift_items,
                    "score": score,
                }
            )

        rows.sort(key=lambda r: r["score"], reverse=True)
        top = rows[:top_k]
        return {
            "tool": "commerce_db_query",
            "status": "success",
            "evidence_level": "A",
            "summary": f"내부 DB에서 후보 제품 {len(top)}개를 계산했습니다.",
            "rows": top,
        }


class MarketingMetricsTool:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_brand_activity(
        self,
        *,
        brand_names: list[str] | None = None,
        platform: str = "oliveyoung",
    ) -> dict[str, Any]:
        stmt = select(PromotionEvent.brand_name, func.count(PromotionEvent.id)).group_by(PromotionEvent.brand_name)
        if brand_names:
            stmt = stmt.where(PromotionEvent.brand_name.in_(brand_names))
        promo_counts = dict(self.session.execute(stmt).all())

        # Rank signal proxy from rank snapshots with strong improvement.
        rank_rows = []
        products = self.session.execute(select(Product).where(Product.platform == platform)).scalars().all()
        for p in products:
            if brand_names and p.brand_name not in brand_names:
                continue
            ranks = self.session.execute(
                select(RankSnapshot).where(RankSnapshot.product_id == p.id).order_by(RankSnapshot.collected_at.asc())
            ).scalars().all()
            if len(ranks) >= 2 and ranks[0].rank_position and ranks[-1].rank_position:
                improvement = ranks[0].rank_position - ranks[-1].rank_position
                if improvement >= 5:
                    rank_rows.append((p.brand_name, improvement))
        signal_counts = Counter([b for b, _ in rank_rows])
        brands = sorted(set(promo_counts) | set(signal_counts))
        by_brand = {
            b: {
                "commerce_promo": int(promo_counts.get(b, 0)),
                "commerce_signal": int(signal_counts.get(b, 0)),
            }
            for b in brands
        }
        total_promo = sum(v["commerce_promo"] for v in by_brand.values())
        total_signal = sum(v["commerce_signal"] for v in by_brand.values())
        return {
            "tool": "marketing_activity_metrics",
            "status": "success",
            "evidence_level": "A",
            "summary": f"브랜드 활동 지표: promo {total_promo}건, signal {total_signal}건",
            "methods": {"commerce_promo": total_promo, "commerce_signal": total_signal},
            "by_brand": by_brand,
        }


class PDPExtractTool:
    def __init__(self, session: Session) -> None:
        self.session = session

    def extract(self, *, product_name: str, platform: str = "oliveyoung") -> dict[str, Any]:
        product = self._find_product(product_name, platform)
        if product is None:
            raise ToolError("no_product_match", f"No product match found for {product_name}", retryable=False)
        pdp = self.session.execute(
            select(PdpSnapshot)
            .where(PdpSnapshot.product_id == product.id)
            .order_by(PdpSnapshot.collected_at.desc())
        ).scalars().first()
        if pdp is None:
            raise ToolError("no_pdp_snapshot", f"No PDP snapshot for {product.product_name}", retryable=False)
        return {
            "tool": "pdp_extract",
            "status": "success",
            "evidence_level": "B",
            "summary": f"{product.brand_name} {product.product_name} PDP 추출 완료",
            "product": {
                "product_id": product.id,
                "brand_name": product.brand_name,
                "product_name": product.product_name,
                "url": product.product_url,
                "price_original": pdp.price_original,
                "price_sale": pdp.price_sale,
                "discount_rate": pdp.discount_rate,
                "volume": pdp.volume,
                "key_message": pdp.key_message,
                "usp": pdp.usp,
                "texture": pdp.texture,
                "promotion_text": pdp.promotion_text,
                "gift_text": pdp.gift_text,
            },
        }

    def _find_product(self, product_name: str, platform: str) -> Product | None:
        products = self.session.execute(select(Product).where(Product.platform == platform)).scalars().all()
        q = product_name.lower().replace(" ", "")
        scored = []
        for p in products:
            name = f"{p.brand_name} {p.product_name}".lower().replace(" ", "")
            if q in name or name in q:
                score = len(set(q) & set(name)) / max(len(set(q) | set(name)), 1) + 1
            else:
                score = len(set(q) & set(name)) / max(len(set(q) | set(name)), 1)
            scored.append((score, p))
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[0][1] if scored and scored[0][0] > 0.25 else None


POSITIVE_MAP = {
    "브러쉬/툴 편의": ["브러쉬", "붓", "툴", "그라데이션", "초보"],
    "버릴 색 없는 구성": ["버릴 색", "구성", "데일리", "색 조합", "활용"],
    "블렌딩 잘됨": ["블렌딩", "잘 펴", "부드럽", "발림"],
    "한정/소장 가치": ["한정", "콜라보", "키티", "패키지", "소장"],
    "가성비": ["가성비", "가격", "증정", "기획", "세트"],
    "지속력": ["지속", "오래", "무너짐"],
}

NEGATIVE_MAP = {
    "가루날림": ["가루", "날림", "흩날"],
    "발색 약함": ["발색 약", "연하", "색이 안", "안 올라"],
    "케이스/패키지 아쉬움": ["케이스", "마감", "깨짐", "불량"],
    "건조/뭉침": ["건조", "뭉침", "각질"],
}


class ReviewAnalyzeTool:
    def __init__(self, session: Session) -> None:
        self.session = session

    def analyze(self, *, product_name: str, limit: int = 100, platform: str = "oliveyoung") -> dict[str, Any]:
        product = PDPExtractTool(self.session)._find_product(product_name, platform)
        if product is None:
            raise ToolError("no_product_match", f"No product match found for {product_name}", retryable=False)
        source_total = self.session.execute(
            select(func.count(Review.id)).where(Review.product_id == product.id)
        ).scalar_one()
        reviews = self.session.execute(
            select(Review)
            .where(Review.product_id == product.id)
            .order_by(Review.written_at.desc())
            .limit(limit)
        ).scalars().all()
        if not reviews:
            raise ToolError("no_reviews", f"No reviews for {product.product_name}", retryable=False)

        rating_dist = Counter(str(r.rating) for r in reviews)
        avg_rating = round(sum(r.rating for r in reviews) / len(reviews), 2)
        pos = self._extract_keywords(reviews, POSITIVE_MAP)
        neg = self._extract_keywords(reviews, NEGATIVE_MAP)
        return {
            "tool": "review_analyze",
            "status": "success",
            "evidence_level": "B",
            "summary": f"{product.brand_name} {product.product_name} 최신 {len(reviews)}건 리뷰 분석 완료",
            "product_basic_info": {
                "product_id": product.id,
                "brand_name": product.brand_name,
                "product_name": product.product_name,
                "url": product.product_url,
            },
            "review_quantitative_analysis": {
                "source_total_reviews": int(source_total),
                "analyzed_review_count": len(reviews),
                "average_rating": avg_rating,
                "rating_distribution": {str(k): int(rating_dist.get(str(k), 0)) for k in range(1, 6)},
            },
            "review_qualitative_analysis": {
                "satisfaction_keywords": pos,
                "dissatisfaction_keywords": neg,
            },
        }

    def _extract_keywords(self, reviews: list[Review], keyword_map: dict[str, list[str]]) -> list[dict[str, Any]]:
        results = []
        for label, patterns in keyword_map.items():
            matched = []
            for r in reviews:
                body = r.review_body
                if any(p in body for p in patterns):
                    matched.append(r)
            if matched:
                rep = sorted(matched, key=lambda r: (r.rating, r.written_at), reverse=True)[0]
                results.append(
                    {
                        "keyword": label,
                        "count": len(matched),
                        "percentage": round(len(matched) / len(reviews) * 100, 2),
                        "representative_review": {
                            "rating": rep.rating,
                            "content": rep.review_body[:500],
                            "created_at": rep.written_at.isoformat(),
                        },
                    }
                )
        results.sort(key=lambda x: x["count"], reverse=True)
        return results


class WebSearchFallbackTool:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None
        if self.settings.web_search_provider == "tavily" and self.settings.tavily_api_key:
            try:
                from tavily import TavilyClient

                self._client = TavilyClient(api_key=self.settings.tavily_api_key)
            except Exception:
                self._client = None

    def search(self, *, query: str, max_results: int = 5) -> dict[str, Any]:
        if self._client is not None:
            response = self._client.search(query=query, max_results=max_results, search_depth="advanced")
            results = response.get("results", [])
            return {
                "tool": "web_search",
                "status": "success",
                "evidence_level": "C",
                "summary": f"Tavily 검색 결과 {len(results)}건",
                "query": query,
                "results": results,
            }
        # Static fallback for local dev without API key.
        results = [
            {
                "title": "올리브영 색조 기획세트 추천 사례",
                "url": "https://example.com/oliveyoung-color-promo",
                "content": "웨이크메이크, 퓌, 롬앤 등 색조 브랜드가 단독 기획세트, 미니 증정, 브러쉬 증정으로 초기 리뷰와 관심을 확보했다는 외부 자료입니다.",
            },
            {
                "title": "SNS 올영세일 쇼핑리스트",
                "url": "https://example.com/social-shopping-list",
                "content": "한정판, 캐릭터 콜라보, 실용적 증정품이 소비자 반응을 자극한다는 쇼핑 리스트 요약입니다.",
            },
        ][:max_results]
        return {
            "tool": "web_search",
            "status": "success",
            "evidence_level": "C",
            "summary": f"Static 검색 결과 {len(results)}건",
            "query": query,
            "results": results,
        }


def create_agent_run(session: Session, *, query: str, request_id: str | None, session_id: str | None, user_id: str | None) -> AgentRun:
    run = AgentRun(
        id=f"run_{uuid.uuid4().hex[:16]}",
        request_id=request_id,
        session_id=session_id,
        user_id=user_id,
        query=query,
        status="running",
    )
    session.add(run)
    session.flush()
    return run


def finish_agent_run(session: Session, run_id: str, *, status: str, final_answer: str | None, warnings: list[str] | None) -> None:
    run = session.get(AgentRun, run_id)
    if not run:
        return
    run.status = status
    run.ended_at = datetime.utcnow()
    run.final_answer = final_answer
    run.warnings = warnings or []
    if run.started_at and run.ended_at:
        run.elapsed_ms = int((run.ended_at - run.started_at).total_seconds() * 1000)
    session.flush()


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


def extract_brands_from_query(query: str) -> list[str]:
    known = ["웨이크메이크", "퓌", "롬앤", "컬러그램", "페리페라", "클리오"]
    return [b for b in known if b in query]


def extract_category_from_query(query: str) -> str | None:
    if any(k in query for k in ["색조", "메이크업", "립", "아이", "팔레트", "쿠션"]):
        return "메이크업"
    if "스킨" in query or "선크림" in query:
        return "스킨케어"
    return None
