"""Self-report survey endpoint — proxy for affective KPIs.

  POST /api/survey/affective  {confidence: 1..5, note?: str}

Just an analytics-event emitter — no separate store needed. The cohort
aggregator (``scripts/metrics.py``) reads these events alongside the rest.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.analytics.schema import EventType, make_event
from app.auth.dependency import current_learner_id
from app.deps import get_analytics_store
from app.logging_conf import new_trace_id
from app.schemas.survey import AffectiveSurveyRequest, AffectiveSurveyResponse

router = APIRouter(prefix="/api/survey", tags=["survey"])


@router.post("/affective", response_model=AffectiveSurveyResponse)
async def affective(
    req: AffectiveSurveyRequest,
    learner_id: str = Depends(current_learner_id),
) -> AffectiveSurveyResponse:
    new_trace_id()
    payload = {"confidence": req.confidence}
    if req.note:
        payload["note"] = req.note
    get_analytics_store().append(make_event(
        learner_id, EventType.AFFECTIVE_SURVEY,
        ts=datetime.now(timezone.utc), **payload,
    ))
    return AffectiveSurveyResponse(ok=True)
