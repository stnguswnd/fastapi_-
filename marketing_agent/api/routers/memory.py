from __future__ import annotations

from fastapi import APIRouter

from marketing_agent.api.schemas import MemoryCreateRequest, MemoryResponse, MemorySearchRequest
from marketing_agent.context import MemoryStore
from marketing_agent.db import get_session

router = APIRouter(prefix="/memory", tags=["memory"])


@router.post("", response_model=dict)
def create_memory(payload: MemoryCreateRequest):
    with get_session() as session:
        item = MemoryStore(session).add_memory(
            user_id=payload.user_id,
            project_id=payload.project_id,
            memory_type=payload.memory_type,
            content=payload.content,
            importance=payload.importance,
            source=payload.source,
            metadata=payload.metadata,
        )
        return {"id": item.id, "status": "created"}


@router.post("/search", response_model=MemoryResponse)
def search_memory(payload: MemorySearchRequest):
    with get_session() as session:
        items = MemoryStore(session).search(
            query=payload.query,
            user_id=payload.user_id,
            project_id=payload.project_id,
            limit=payload.limit,
        )
        return MemoryResponse(items=items)
