"""REST diagnostic endpoint — CEFR placement test.

POST /api/diagnostic/start    -> first probe
POST /api/diagnostic/respond  -> next probe; on last probe the CEFREstimate
                                  is computed (Opus, DEEP tier) and returned.

The placement runs to completion (5 probes); adaptive early-exit is a Phase 2
extension (see ``Diagnostic.next_probe``).
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.agents.diagnostic import Diagnostic
from app.analytics.schema import EventType, make_event
from app.auth.dependency import current_learner_id
from app.deps import get_analytics_store, get_llm, get_placement_store
from app.diagnostic.probes import PROBES_BY_ID
from app.diagnostic.schema import ProbeResponse
from app.logging_conf import new_trace_id
from app.schemas.diagnostic import (
    ProbeView, RespondRequest, RespondResponse, StartResponse,
)

router = APIRouter(prefix="/api/diagnostic", tags=["diagnostic"])


def _to_view(probe) -> ProbeView:
    return ProbeView(
        id=probe.id, cefr_target=probe.cefr_target, skill=probe.skill,
        prompt_en=probe.prompt_en, instruction_ko=probe.instruction_ko,
    )


@router.post("/start", response_model=StartResponse)
async def start() -> StartResponse:
    new_trace_id()
    diag = Diagnostic(get_llm())
    session = get_placement_store().create()
    first = diag.first_probe()
    return StartResponse(
        session_id=session.id, probe=_to_view(first), total_probes=len(diag._probes)
    )


@router.post("/respond", response_model=RespondResponse)
async def respond(
    req: RespondRequest,
    learner_id: str = Depends(current_learner_id),
) -> RespondResponse:
    new_trace_id()
    store = get_placement_store()
    if store.get(req.session_id) is None:
        raise HTTPException(404, detail="unknown placement session")
    if req.probe_id not in PROBES_BY_ID:
        raise HTTPException(400, detail=f"unknown probe '{req.probe_id}'")

    session = store.add_response(
        req.session_id, ProbeResponse(probe_id=req.probe_id, text=req.text)
    )

    diag = Diagnostic(get_llm())
    completed_ids = [r.probe_id for r in session.responses]
    next_p = diag.next_probe(completed_ids)
    if next_p is not None:
        return RespondResponse(
            next_probe=_to_view(next_p),
            remaining=len(diag._probes) - len(completed_ids),
        )

    # All probes answered -> finalize and compute CEFREstimate (Opus).
    estimate = await diag.estimate(session.responses)
    store.finalize(req.session_id)
    get_analytics_store().append(make_event(
        learner_id, EventType.PLACEMENT_DONE,
        ts=datetime.now(timezone.utc),
        cefr_overall=estimate.cefr_overall, skills=dict(estimate.skills),
    ))
    return RespondResponse(estimate=estimate.to_dict(), remaining=0)
