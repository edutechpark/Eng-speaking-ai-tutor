"""REST endpoints for Agent 10 (Assessment).

POST /api/session/finish — given the session's turns, judge the Can-Do attempt
and upsert a MasteryRecord. The verdict is returned for immediate UI display;
Curriculum will pick it up server-side on its next call.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.agents.assessment import Assessment
from app.analytics.schema import EventType, make_event
from app.assessment.schema import SessionPerformance, TurnRecord
from app.content.registry import ALL_SCENARIOS
from app.curriculum.schema import MasteryRecord
from app.deps import get_analytics_store, get_llm, get_mastery_store
from app.logging_conf import new_trace_id
from app.schemas.assessment import FinishSessionRequest, MasteryVerdictResponse

router = APIRouter(prefix="/api/session", tags=["session"])


@router.post("/finish", response_model=MasteryVerdictResponse)
async def finish_session(req: FinishSessionRequest) -> MasteryVerdictResponse:
    new_trace_id()
    scenario = ALL_SCENARIOS.get(req.scenario_id)
    if scenario is None:
        raise HTTPException(404, detail=f"unknown scenario '{req.scenario_id}'")

    store = get_mastery_store()
    prior = [m for m in store.list(req.learner_id) if m.scenario_id == req.scenario_id]

    perf = SessionPerformance(
        scenario_id=req.scenario_id,
        cefr_target=scenario.cefr_target,
        can_do=scenario.can_do,
        turns=[
            TurnRecord(learner_text=t.learner_text, pronunciation_avg=t.pronunciation_avg)
            for t in req.turns
        ],
        used_expressions=req.used_expressions,
        prior_mastery_attempts=len(prior),
    )
    verdict = await Assessment(get_llm()).judge(perf)

    # Persist to MasteryStore — Curriculum reads from here on its next call.
    score_avg = float(statistics.mean(verdict.scores.values())) if verdict.scores else 0.0
    store.record(
        req.learner_id,
        MasteryRecord(
            scenario_id=verdict.scenario_id,
            cefr=verdict.cefr_target,
            score_avg=score_avg * 25.0,           # 1..4 -> ~25..100 for downstream consumers
            mastered=verdict.mastered,
            last_judged_iso=datetime.now(timezone.utc).isoformat(),
        ),
    )

    # Analytics: powers dashboard avg_score / mastery_by_domain / weak_areas.
    get_analytics_store().append(make_event(
        req.learner_id, EventType.SESSION_FINISHED,
        ts=datetime.now(timezone.utc),
        scenario_id=verdict.scenario_id,
        score_avg=score_avg * 25.0,
        mastered=verdict.mastered,
        missing=list(verdict.missing),
    ))
    return MasteryVerdictResponse(**verdict.to_dict())
