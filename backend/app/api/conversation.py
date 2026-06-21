"""REST conversation endpoint — text turn (simplest path to exercise the agents).

POST /api/conversation/turn  -> Orchestrator -> Conversation Partner reply +
deep feedback (error_correction). Pronunciation coaching is omitted for text
turns (no audio); see /ws/voice for the full voice loop.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.agents.base import LearnerProfile, TurnContext
from app.agents.conversation_partner import ConversationPartner
from app.analytics.schema import EventType, make_event
from app.auth.dependency import current_learner_id
from app.content.registry import ALL_SCENARIOS as SCENARIOS
from app.deps import (
    get_analytics_store, get_feedback_runner, get_llm, get_orchestrator, get_srs_agent,
)
from app.llm.client import Message
from app.logging_conf import new_trace_id
from app.schemas.conversation import (
    HintRequest, HintResponse, TextTurnRequest, TurnResponse,
)

router = APIRouter(prefix="/api/conversation", tags=["conversation"])


@router.get("/scenarios")
async def list_scenarios() -> dict:
    """All available scenarios grouped by domain — drives the frontend picker."""
    from app.content.registry import DOMAINS

    return {
        "domains": [
            {
                "number": d.number,
                "name": d.name,
                "scenarios": [
                    {
                        "id": s.id, "title": s.title, "cefr_target": s.cefr_target,
                        "can_do": s.can_do, "opening_line": s.opening_line,
                    }
                    for s in d.scenarios
                ],
            }
            for d in DOMAINS
        ]
    }


@router.post("/turn", response_model=TurnResponse)
async def text_turn(
    req: TextTurnRequest,
    learner_id: str = Depends(current_learner_id),
) -> TurnResponse:
    trace_id = new_trace_id()
    scenario = SCENARIOS.get(req.scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail=f"unknown scenario '{req.scenario_id}'")

    ctx = TurnContext(
        learner=LearnerProfile(
            id=learner_id, cefr_overall=req.cefr_overall,
            affective_tone=req.affective_tone,
        ),
        scenario=scenario,
        history=[Message(role=h.role, content=h.content) for h in req.history],
        user_text=req.user_text,
    )

    # Real-time path: spoken reply.
    result = await get_orchestrator().handle_turn(ctx)

    # Persist newly-used target expressions to the SRS queue (idempotent).
    # First-time usage creates an item due tomorrow; re-use is a no-op.
    if result.used_expressions:
        get_srs_agent().enqueue_used(
            learner_id, result.used_expressions, scenario.id,
        )

    # Deep-feedback path: text turns have no audio, so pronunciation is skipped.
    # In a streamed UI this would arrive after the reply; REST returns both at once.
    bundle = await get_feedback_runner().run(ctx, used_expressions=result.used_expressions)

    get_analytics_store().append(make_event(
        learner_id, EventType.TURN_COMPLETED,
        ts=datetime.now(timezone.utc),
        scenario_id=scenario.id, used_count=len(result.used_expressions),
    ))

    return TurnResponse(
        reply_text=result.reply_text,
        async_jobs=result.async_jobs,
        used_expressions=result.used_expressions,
        feedback=bundle.to_dict(),
        trace_id=trace_id,
    )


@router.post("/hint", response_model=HintResponse)
async def hint(
    req: HintRequest,
    learner_id: str = Depends(current_learner_id),
) -> HintResponse:
    """Scaffolding hint (ZPD): three reveal levels + Korean note.

    Out-of-band — does NOT interrupt the role-play. The UI shows it on demand
    (e.g. when the learner taps a "도움말" button) and reveals levels 1→3
    progressively (fading scaffolding as the learner gains confidence).
    """
    new_trace_id()
    scenario = SCENARIOS.get(req.scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail=f"unknown scenario '{req.scenario_id}'")
    ctx = TurnContext(
        learner=LearnerProfile(
            id=learner_id, cefr_overall=req.cefr_overall,
            affective_tone=req.affective_tone,
        ),
        scenario=scenario,
        history=[Message(role=h.role, content=h.content) for h in req.history],
        user_text="",
    )
    hint_card = await ConversationPartner(get_llm()).suggest_followup(ctx)
    get_analytics_store().append(make_event(
        learner_id, EventType.HINT_REQUESTED,
        ts=datetime.now(timezone.utc), scenario_id=scenario.id,
    ))
    return HintResponse(**hint_card)
