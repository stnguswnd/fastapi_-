from __future__ import annotations

import argparse
import os
import random
from datetime import datetime, timedelta

from marketing_agent.db import Base, create_all, get_engine, get_session
from marketing_agent.models import (
    PdpSnapshot,
    PriceSnapshot,
    Product,
    PromotionEvent,
    RankSnapshot,
    Review,
    ReviewCountSnapshot,
)


PRODUCTS = [
    {
        "brand": "웨이크메이크",
        "name": "소프트 블러링 아이 팔레트",
        "category": "메이크업",
        "url": "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000216464",
        "original": 34000,
        "sale": 23800,
        "key_message": "나만의 퍼스널 컬러에 맞춘 톤별 맞춤 아이 팔레트",
        "usp": "16구 구성, 세밀한 컬러 레이어링, 슬림 패키지, 톤별 맞춤 컬러",
        "texture": "부드럽게 블렌딩되는 매트 텍스처, 가루 날림 없이 밀착되는 제형",
        "promo": "올리브영 단독 기획 / 캐릭터 콜라보 패키지",
        "gift": "섀도우 브러쉬 증정",
        "rank_start": 58,
        "rank_end": 12,
        "review_start": 2650,
        "review_end": 3096,
        "rating": 4.8,
        "event_type": "단독기획",
        "gift_items": ["섀도우 브러쉬"],
    },
    {
        "brand": "퓌",
        "name": "립앤치크 블러리 푸딩팟",
        "category": "메이크업",
        "url": "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=F000000000001",
        "original": 22000,
        "sale": 17600,
        "key_message": "립과 치크를 하나로 완성하는 말랑한 푸딩 제형",
        "usp": "립앤치크 멀티 유즈, 35컬러, 블러리 마무리, 어워즈 기획 구성",
        "texture": "폭신하고 보송한 푸딩 텍스처",
        "promo": "어워즈 수상 기념 한정 기획세트",
        "gift": "미니 퍼프 증정",
        "rank_start": 42,
        "rank_end": 7,
        "review_start": 9450,
        "review_end": 10074,
        "rating": 4.5,
        "event_type": "어워즈기획",
        "gift_items": ["미니 퍼프"],
    },
    {
        "brand": "롬앤",
        "name": "더 쥬시 래스팅 틴트",
        "category": "메이크업",
        "url": "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=R000000000001",
        "original": 13000,
        "sale": 8900,
        "key_message": "맑고 탱글한 과즙광 틴트",
        "usp": "톤온톤 립 조합, 웜쿨 컬러 큐레이션, 미니 제품 체험 기획",
        "texture": "끈적임 적은 글로우 텍스처",
        "promo": "신제품 체험형 미니 증정 기획",
        "gift": "미니 립 증정",
        "rank_start": 35,
        "rank_end": 18,
        "review_start": 12000,
        "review_end": 12220,
        "rating": 4.7,
        "event_type": "증정기획",
        "gift_items": ["미니 립"],
    },
    {
        "brand": "컬러그램",
        "name": "누디 블러 스틱",
        "category": "메이크업",
        "url": "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=C000000000001",
        "original": 14000,
        "sale": 9800,
        "key_message": "누디한 블러 립을 쉽게 완성하는 스틱",
        "usp": "한정 컬러, 미니 립스틱 증정, 올리브영 단독 구성",
        "texture": "보송한 블러 텍스처",
        "promo": "5월 말 런칭 단독 기획세트",
        "gift": "한정 컬러 미니 립스틱 증정",
        "rank_start": 90,
        "rank_end": 45,
        "review_start": 260,
        "review_end": 520,
        "rating": 4.6,
        "event_type": "런칭기획",
        "gift_items": ["미니 립스틱"],
    },
]

POSITIVE_REVIEWS = [
    "브러쉬가 같이 들어있어서 초보자도 그라데이션 하기 편하고 색 조합이 좋아요.",
    "버릴 색 없는 구성이라 데일리로 매일 쓰기 좋고 가성비가 좋아요.",
    "한정 콜라보 패키지가 너무 귀엽고 소장 가치가 있어서 바로 구매했어요.",
    "블렌딩이 부드럽게 잘 되고 발림도 좋아서 만족합니다.",
    "기획세트에 증정품까지 있어서 올리브영 세일 때 사길 잘했어요.",
    "지속력이 생각보다 오래가고 색 조합이 활용도 높아요.",
]
NEGATIVE_REVIEWS = [
    "색은 예쁜데 가루날림이 조금 있어서 브러쉬를 잘 털고 써야 해요.",
    "발색이 생각보다 약해서 여러 번 올려야 합니다.",
    "케이스 마감이 살짝 아쉬워요. 그래도 구성은 괜찮습니다.",
    "건조한 날에는 조금 뭉침이 있어요.",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-path", default="./data/marketing_agent.sqlite")
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    os.environ["DATABASE_URL"] = f"sqlite:///{args.db_path}"

    engine = get_engine()
    if args.reset:
        Base.metadata.drop_all(bind=engine)
    create_all()

    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=60)
    mid = today - timedelta(days=30)

    with get_session() as session:
        if session.query(Product).count() > 0 and not args.reset:
            print("Sample data already exists. Use --reset to recreate.")
            return
        for idx, item in enumerate(PRODUCTS, start=1):
            p = Product(
                platform="oliveyoung",
                platform_product_id=f"sample_{idx}",
                brand_name=item["brand"],
                product_name=item["name"],
                category_large=item["category"],
                product_url=item["url"],
                first_seen_at=start,
                last_seen_at=today,
            )
            session.add(p)
            session.flush()
            disc = round((item["original"] - item["sale"]) / item["original"] * 100, 2)
            session.add(
                PdpSnapshot(
                    product_id=p.id,
                    collected_at=today,
                    price_original=item["original"],
                    price_sale=item["sale"],
                    discount_rate=disc,
                    volume="14g" if "팔레트" in item["name"] else "3.5g",
                    key_message=item["key_message"],
                    usp=item["usp"],
                    texture=item["texture"],
                    promotion_text=item["promo"],
                    gift_text=item["gift"],
                    raw_text=f"{item['key_message']} {item['usp']} {item['promo']} {item['gift']}",
                )
            )
            for dt, rank, reviews in [
                (start, item["rank_start"], item["review_start"]),
                (mid, int((item["rank_start"] + item["rank_end"]) / 2), int((item["review_start"] + item["review_end"]) / 2)),
                (today, item["rank_end"], item["review_end"]),
            ]:
                # Price is lower toward event period.
                price_sale = item["sale"] if dt >= mid else int(item["original"] * 0.9)
                session.add(PriceSnapshot(product_id=p.id, collected_at=dt, price_original=item["original"], price_sale=price_sale, discount_rate=round((item["original"]-price_sale)/item["original"]*100,2)))
                session.add(RankSnapshot(product_id=p.id, collected_at=dt, category_path="메이크업/색조", rank_position=rank))
                session.add(ReviewCountSnapshot(product_id=p.id, collected_at=dt, review_count=reviews, rating_avg=item["rating"]))
            session.add(
                PromotionEvent(
                    product_id=p.id,
                    brand_name=item["brand"],
                    event_type=item["event_type"],
                    event_name=item["promo"],
                    event_start_at=mid,
                    event_end_at=today,
                    detected_at=mid,
                    gift_items=item["gift_items"],
                    is_exclusive="단독" in item["promo"] or "한정" in item["promo"],
                    source_text=f"{item['promo']} / {item['gift']}",
                    source_url=item["url"],
                )
            )
            # Create 120 recent reviews per product.
            for r_idx in range(120):
                body = random.choice(POSITIVE_REVIEWS if r_idx % 5 != 0 else NEGATIVE_REVIEWS)
                if item["gift_items"] and r_idx % 3 == 0:
                    body += f" {item['gift']} 혜택도 만족스러워요."
                rating = 5 if body in POSITIVE_REVIEWS or "만족" in body or "좋" in body else random.choice([3, 4])
                if any(k in body for k in ["아쉬", "가루", "약", "건조"]):
                    rating = random.choice([3, 4])
                session.add(
                    Review(
                        product_id=p.id,
                        platform_review_id=f"{p.id}_{r_idx}",
                        rating=rating,
                        review_body=body,
                        written_at=today - timedelta(days=random.randint(0, 14)),
                        collected_at=today,
                        options="sample",
                        helpful_count=random.randint(0, 20),
                    )
                )
    print(f"Seeded sample data into {args.db_path}")


if __name__ == "__main__":
    main()
