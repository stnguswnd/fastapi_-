from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from marketing_agent.llm import LLMClient
from marketing_agent.models import EvidenceItem, MemoryItem


@dataclass
class Evidence:
    claim: str
    evidence_level: str
    source_tool: str
    source_ref: str | None = None
    raw_value: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim": self.claim,
            "evidence_level": self.evidence_level,
            "source_tool": self.source_tool,
            "source_ref": self.source_ref,
            "raw_value": self.raw_value or {},
        }


class EvidenceLedger:
    def __init__(self) -> None:
        self.items: list[Evidence] = []

    def add(self, claim: str, level: str, source_tool: str, **kwargs: Any) -> None:
        self.items.append(
            Evidence(
                claim=claim,
                evidence_level=level,
                source_tool=source_tool,
                source_ref=kwargs.get("source_ref"),
                raw_value=kwargs.get("raw_value"),
            )
        )

    def extend_from_dicts(self, items: list[dict[str, Any]]) -> None:
        for item in items:
            self.items.append(
                Evidence(
                    claim=item["claim"],
                    evidence_level=item["evidence_level"],
                    source_tool=item["source_tool"],
                    source_ref=item.get("source_ref"),
                    raw_value=item.get("raw_value"),
                )
            )

    def by_level(self) -> dict[str, list[Evidence]]:
        grouped: dict[str, list[Evidence]] = {k: [] for k in ["A", "B", "C", "D", "E"]}
        for item in self.items:
            grouped.setdefault(item.evidence_level, []).append(item)
        return grouped

    def to_dicts(self) -> list[dict[str, Any]]:
        return [item.to_dict() for item in self.items]


class ContextPackBuilder:
    """Builds a compact, source-prioritized context for synthesis.

    This is the core context-engineering layer:
    - A/B evidence first
    - C evidence as fallback
    - D only if it explains an inference
    - E must be included as limitations
    """

    def __init__(self, token_budget: int = 6000) -> None:
        self.token_budget = token_budget

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        # Korean/English mixed heuristic. Good enough for budget control.
        return max(1, math.ceil(len(text) / 3.2))

    def build(
        self,
        *,
        user_query: str,
        evidence_items: list[dict[str, Any]],
        tool_results: list[dict[str, Any]],
        memories: list[dict[str, Any]] | None = None,
        warnings: list[str] | None = None,
    ) -> dict[str, Any]:
        grouped = {k: [] for k in ["A", "B", "C", "D", "E"]}
        for item in evidence_items:
            grouped.setdefault(item.get("evidence_level", "D"), []).append(item)

        sections: list[dict[str, Any]] = []
        used_tokens = self._estimate_tokens(user_query)

        def add_section(title: str, body: Any, priority: int) -> None:
            nonlocal used_tokens
            text = str(body)
            cost = self._estimate_tokens(text)
            if used_tokens + cost <= self.token_budget:
                sections.append({"title": title, "body": body, "priority": priority, "estimated_tokens": cost})
                used_tokens += cost

        add_section("user_query", user_query, 100)
        if memories:
            add_section("retrieved_memories", memories[:5], 90)
        for level, priority in [("A", 80), ("B", 70), ("C", 50), ("D", 30), ("E", 100)]:
            if grouped.get(level):
                add_section(f"evidence_{level}", grouped[level], priority)
        if warnings:
            add_section("warnings", warnings, 100)
        # Include compact tool summaries, not raw dumps.
        compact_results = []
        for tr in tool_results[-10:]:
            compact_results.append(
                {
                    "tool": tr.get("tool"),
                    "status": tr.get("status"),
                    "summary": tr.get("summary"),
                }
            )
        add_section("tool_summaries", compact_results, 40)

        return {"sections": sections, "estimated_tokens": used_tokens, "budget": self.token_budget}


class MemoryStore:
    """Supabase/Postgres-ready memory store.

    Local SQLite uses keyword retrieval. In production, enable pgvector with sql/init_supabase.sql
    and use embeddings for semantic search.
    """

    def __init__(self, session: Session) -> None:
        self.session = session
        self.llm = LLMClient()

    def add_memory(
        self,
        *,
        user_id: str | None,
        project_id: str | None,
        memory_type: str,
        content: str,
        importance: int = 1,
        source: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> MemoryItem:
        embedding = self.llm.embed(content)
        item = MemoryItem(
            user_id=user_id,
            project_id=project_id,
            memory_type=memory_type,
            content=content,
            importance=importance,
            source=source,
            memory_metadata=metadata or {},
            embedding_json=embedding,
        )
        self.session.add(item)
        self.session.flush()
        return item

    def search(
        self,
        *,
        query: str,
        user_id: str | None = None,
        project_id: str | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        # Portable fallback retrieval. If you later use pgvector, replace this method with vector SQL.
        terms = [t.strip() for t in query.replace("/", " ").replace(",", " ").split() if len(t.strip()) >= 2]
        stmt = select(MemoryItem)
        filters = []
        if user_id:
            filters.append(MemoryItem.user_id == user_id)
        if project_id:
            filters.append(MemoryItem.project_id == project_id)
        if terms:
            filters.append(or_(*[MemoryItem.content.ilike(f"%{term}%") for term in terms[:8]]))
        if filters:
            from sqlalchemy import and_

            stmt = stmt.where(and_(*filters))
        stmt = stmt.order_by(MemoryItem.importance.desc(), MemoryItem.updated_at.desc()).limit(limit)
        rows = self.session.execute(stmt).scalars().all()
        return [
            {
                "id": row.id,
                "memory_type": row.memory_type,
                "content": row.content,
                "importance": row.importance,
                "metadata": row.memory_metadata or {},
            }
            for row in rows
        ]


def persist_evidence_items(session: Session, agent_run_id: str | None, evidence_items: list[dict[str, Any]]) -> None:
    for item in evidence_items:
        session.add(
            EvidenceItem(
                agent_run_id=agent_run_id,
                claim=item.get("claim", ""),
                evidence_level=item.get("evidence_level", "D"),
                source_tool=item.get("source_tool", "unknown"),
                source_ref=item.get("source_ref"),
                raw_value=item.get("raw_value") or {},
            )
        )
