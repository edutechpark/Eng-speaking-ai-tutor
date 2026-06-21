"""REST endpoint for Agent 8 (Motivation / Affective).

GET /api/motivation/today?learner_id=anon — assembles ActivitySignals from
the analytics + SRS stores, classifies the affective state, and returns one
MotivationCard. The card's ``tone`` field is the canonical source of truth
for LearnerProfile.affective_tone in this session.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.affective.signals import ActivitySignals
from app.agents.motivation import Motivation
from app.analytics.aggregator import (
    avg_score_last_n_days, sessions_last_n_days, streak_days,
)
from app.auth.dependency import current_learner_id
from app.deps import get_analytics_store, get_llm, get_srs_agent
from app.logging_conf import new_trace_id
from app.schemas.motivation import MotivationCardResponse

router = APIRouter(prefix="/api/motivation", tags=["motivation"])


def _days_since_last_activity(events, now: datetime) -> int:
    """Return whole days since the most recent event; 9999 if never active."""
    if not events:
        return 9999
    latest = max(e.ts for e in events)
    delta = now - latest
    return max(0, delta.days)


@router.get("/today", response_model=MotivationCardResponse)
async def today(
    learner_id: str = Depends(current_learner_id),
) -> MotivationCardResponse:
    new_trace_id()
    now = datetime.now(timezone.utc)
    events = get_analytics_store().list(learner_id)

    signals = ActivitySignals(
        streak_days=streak_days(events, now=now),
        sessions_last_7d=sessions_last_n_days(events, 7, now=now),
        avg_score_last_7d=avg_score_last_n_days(events, 7, now=now),
        srs_due_today=get_srs_agent().count_due(learner_id, now=now),
        days_since_last_activity=_days_since_last_activity(events, now),
    )
    card = await Motivation(get_llm()).today(signals)
    return MotivationCardResponse(**card.to_dict())
