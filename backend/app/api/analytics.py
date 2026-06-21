"""REST endpoint for Agent 7 (Learning Analytics).

GET /api/analytics/dashboard — composed snapshot for the current learner.
``learner_id`` comes from the JWT (Authorization: Bearer <jwt>), or
``"anon"`` for unauthenticated requests (backward compatible).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.auth.dependency import current_learner_id
from app.deps import get_analytics_agent
from app.logging_conf import new_trace_id
from app.schemas.analytics import DashboardResponse

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/dashboard", response_model=DashboardResponse)
async def dashboard(
    learner_id: str = Depends(current_learner_id),
    cefr: str = Query("A1"),
) -> DashboardResponse:
    new_trace_id()
    snap = await get_analytics_agent().dashboard(learner_id, cefr)
    return DashboardResponse(**snap.to_dict())
