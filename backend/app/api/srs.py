"""REST endpoints for Agent 6 (Spaced Repetition).

GET  /api/srs/count?learner_id=X         -> due item count (cheap; powers UI badges)
GET  /api/srs/due?learner_id=X&limit=10  -> due items + LLM context variations
POST /api/srs/review                     -> record review rating, return next interval
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from app.analytics.schema import EventType, make_event
from app.auth.dependency import current_learner_id
from app.deps import get_analytics_store, get_srs_agent
from app.logging_conf import new_trace_id
from app.schemas.srs import (
    CountResponse, DueItemOut, DueResponse, ReviewRequest, ReviewResponse,
)
from app.srs.schema import Rating

router = APIRouter(prefix="/api/srs", tags=["srs"])


@router.get("/count", response_model=CountResponse)
async def count(
    learner_id: str = Depends(current_learner_id),
) -> CountResponse:
    new_trace_id()
    return CountResponse(count_due=get_srs_agent().count_due(learner_id))


@router.get("/due", response_model=DueResponse)
async def due(
    learner_id: str = Depends(current_learner_id),
    limit: int = Query(10, ge=1, le=50),
) -> DueResponse:
    new_trace_id()
    agent = get_srs_agent()
    pairs = await agent.due_items(learner_id, limit=limit)
    return DueResponse(
        items=[
            DueItemOut(
                expression=item.expression,
                scenario_id_origin=item.scenario_id_origin,
                stability_days=item.stability,
                reps=item.reps,
                context_variation_en=variation,
            )
            for item, variation in pairs
        ],
        count_due_total=agent.count_due(learner_id),
    )


@router.post("/review", response_model=ReviewResponse)
async def review(
    req: ReviewRequest,
    learner_id: str = Depends(current_learner_id),
) -> ReviewResponse:
    new_trace_id()
    try:
        rating = Rating(req.rating)
    except ValueError:
        raise HTTPException(400, detail=f"invalid rating '{req.rating}'")
    agent = get_srs_agent()
    try:
        updated = agent.record_review(learner_id, req.expression, rating)
    except KeyError as e:
        raise HTTPException(404, detail=str(e))
    now = datetime.now(timezone.utc)
    next_in = max(0.0, (updated.due_at - now).total_seconds() / 86400.0)
    get_analytics_store().append(make_event(
        learner_id, EventType.SRS_REVIEW, ts=now,
        expression=updated.expression, rating=rating.value,
        next_review_in_days=next_in,
    ))
    return ReviewResponse(
        expression=updated.expression,
        reps=updated.reps,
        stability_days=updated.stability,
        next_review_in_days=round(next_in, 2),
    )
