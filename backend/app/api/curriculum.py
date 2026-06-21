"""REST endpoint for Curriculum/Path (Agent 5).

POST /api/curriculum/next — given the learner's CEFR (and optionally any
client-supplied state), return ONE recommended next activity with a Korean
rationale.

Server-side enrichment (Phase 1): when the request omits ``mastery`` /
``completed_scenario_ids`` / ``due_srs_count``, the server pulls them from
``MasteryStore`` / ``SrsStore`` for the (anon) learner. This is the
preferred path — the frontend only sends ``learner_cefr`` and the server
assembles the full ``LearningState``.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.agents.curriculum import CurriculumPath
from app.auth.dependency import current_learner_id
from app.content.registry import ALL_SCENARIOS
from app.curriculum.schema import (
    LearningState, MasteryRecord, RecentPerformance,
)
from app.deps import get_llm, get_mastery_store, get_srs_agent
from app.logging_conf import new_trace_id
from app.schemas.curriculum import NextActivityRequest, NextActivityResponse

router = APIRouter(prefix="/api/curriculum", tags=["curriculum"])


@router.post("/next", response_model=NextActivityResponse)
async def next_activity(
    req: NextActivityRequest,
    learner_id: str = Depends(current_learner_id),
) -> NextActivityResponse:
    new_trace_id()

    # ── Server-side enrichment: client-supplied state wins, otherwise
    #    we pull from in-process stores (which become DB-backed in Phase 2).
    if req.mastery:
        mastery = [
            MasteryRecord(
                scenario_id=m.scenario_id, cefr=m.cefr,
                score_avg=m.score_avg, mastered=m.mastered,
            )
            for m in req.mastery
        ]
    else:
        mastery = get_mastery_store().list(learner_id)

    completed = req.completed_scenario_ids or \
        get_mastery_store().completed_scenario_ids(learner_id)

    # Client may pass a hint; server-side count is the truth when client says 0.
    due_count = req.due_srs_count or get_srs_agent().count_due(learner_id)

    state = LearningState(
        learner_cefr=req.learner_cefr,
        goal=req.goal,
        mastery=mastery,
        recent=RecentPerformance(
            sessions_last_7d=req.recent.sessions_last_7d,
            avg_minutes_per_session=req.recent.avg_minutes_per_session,
            avg_accuracy=req.recent.avg_accuracy,
            avg_fluency=req.recent.avg_fluency,
        ),
        due_srs_count=due_count,
        completed_scenario_ids=completed,
    )
    rec = await CurriculumPath(get_llm()).recommend_next(
        state, list(ALL_SCENARIOS.values())
    )
    return NextActivityResponse(**rec.to_dict())
