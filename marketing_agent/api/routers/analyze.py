from __future__ import annotations

from fastapi import APIRouter, Request

from marketing_agent.agent.graph import run_agent
from marketing_agent.api.schemas import AnalyzeRequest, AnalyzeResponse

router = APIRouter(prefix="/analyze", tags=["analyze"])


@router.post("", response_model=AnalyzeResponse)
def analyze(payload: AnalyzeRequest, request: Request):
    result = run_agent(
        payload.query,
        session_id=payload.session_id,
        user_id=payload.user_id,
        project_id=payload.project_id,
        request_id=request.state.request_id,
    )
    return AnalyzeResponse(
        request_id=request.state.request_id,
        session_id=result.get("session_id"),
        agent_run_id=result.get("agent_run_id"),
        answer=result.get("final_answer") or result.get("draft_answer") or "",
        evidence_items=result.get("evidence_items", []),
        warnings=result.get("warnings", []),
        critique=result.get("critique", {}),
    )
