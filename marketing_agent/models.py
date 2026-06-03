from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from marketing_agent.db import Base


def uuid_str() -> str:
    return str(uuid.uuid4())


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(50), default="oliveyoung", index=True)
    platform_product_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    brand_name: Mapped[str] = mapped_column(String(200), index=True)
    product_name: Mapped[str] = mapped_column(String(500), index=True)
    category_large: Mapped[str | None] = mapped_column(String(200), index=True)
    category_medium: Mapped[str | None] = mapped_column(String(200), nullable=True)
    product_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    pdp_snapshots: Mapped[list["PdpSnapshot"]] = relationship(back_populates="product")
    reviews: Mapped[list["Review"]] = relationship(back_populates="product")

    __table_args__ = (
        UniqueConstraint("platform", "brand_name", "product_name", name="uq_product_identity"),
    )


class PdpSnapshot(Base):
    __tablename__ = "pdp_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    price_original: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price_sale: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[str | None] = mapped_column(String(100), nullable=True)
    key_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    usp: Mapped[str | None] = mapped_column(Text, nullable=True)
    texture: Mapped[str | None] = mapped_column(Text, nullable=True)
    usage: Mapped[str | None] = mapped_column(Text, nullable=True)
    ingredients: Mapped[str | None] = mapped_column(Text, nullable=True)
    promotion_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    gift_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    product: Mapped[Product] = relationship(back_populates="pdp_snapshots")


class PriceSnapshot(Base):
    __tablename__ = "price_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    price_original: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price_sale: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_rate: Mapped[float | None] = mapped_column(Float, nullable=True)


class RankSnapshot(Base):
    __tablename__ = "rank_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    category_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    rank_position: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ReviewCountSnapshot(Base):
    __tablename__ = "review_count_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    review_count: Mapped[int] = mapped_column(Integer)
    rating_avg: Mapped[float | None] = mapped_column(Float, nullable=True)


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    platform_review_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    rating: Mapped[int] = mapped_column(Integer)
    review_body: Mapped[str] = mapped_column(Text)
    written_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    options: Mapped[str | None] = mapped_column(String(500), nullable=True)
    helpful_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    review_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)

    product: Mapped[Product] = relationship(back_populates="reviews")


class PromotionEvent(Base):
    __tablename__ = "promotion_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    brand_name: Mapped[str] = mapped_column(String(200), index=True)
    event_type: Mapped[str] = mapped_column(String(100), index=True)
    event_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    event_start_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    event_end_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    gift_items: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    is_exclusive: Mapped[bool] = mapped_column(Boolean, default=False)
    source_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"run_{uuid.uuid4().hex[:16]}")
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    user_id: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    query: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(50), default="running", index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    elapsed_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    final_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    run_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class ToolRun(Base):
    __tablename__ = "tool_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"tool_{uuid.uuid4().hex[:16]}")
    agent_run_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    tool_name: Mapped[str] = mapped_column(String(100), index=True)
    input_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    output_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(50), index=True)
    error_type: Mapped[str | None] = mapped_column(String(200), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    elapsed_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class EvidenceItem(Base):
    __tablename__ = "evidence_items"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"ev_{uuid.uuid4().hex[:16]}")
    agent_run_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    claim: Mapped[str] = mapped_column(Text)
    evidence_level: Mapped[str] = mapped_column(String(10), index=True)  # A/B/C/D/E
    source_tool: Mapped[str] = mapped_column(String(100), index=True)
    source_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)
    raw_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MemoryItem(Base):
    __tablename__ = "memory_items"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"mem_{uuid.uuid4().hex[:16]}")
    user_id: Mapped[str | None] = mapped_column(String(200), index=True, nullable=True)
    project_id: Mapped[str | None] = mapped_column(String(200), index=True, nullable=True)
    memory_type: Mapped[str] = mapped_column(String(100), index=True)
    content: Mapped[str] = mapped_column(Text)
    importance: Mapped[int] = mapped_column(Integer, default=1)
    source: Mapped[str | None] = mapped_column(String(200), nullable=True)
    memory_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    embedding_json: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
