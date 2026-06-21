"""REST endpoint for Agent 9 (Content Generator) — admin-only in production.

POST /api/admin/contentgen/generate — runs Opus to produce scenarios. Does
NOT persist to disk (use the CLI for that), only returns the batch so an
operator can preview before promoting via ``scripts/contentgen.py approve``.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.agents.content_generator import ContentGenerator
from app.contentgen.schema import ContentRequest, validate_request
from app.deps import get_llm
from app.logging_conf import new_trace_id
from app.schemas.contentgen import (
    GenerateRequest, GenerateResponse, GeneratedScenarioOut,
)

router = APIRouter(prefix="/api/admin/contentgen", tags=["contentgen"])


@router.post("/generate", response_model=GenerateResponse)
async def generate(req: GenerateRequest) -> GenerateResponse:
    new_trace_id()
    creq = ContentRequest(
        domain=req.domain, cefr_target=req.cefr.upper(),
        count=req.count, can_do_hint=req.can_do_hint,
    )
    problems = validate_request(creq)
    if problems:
        raise HTTPException(status_code=400, detail="; ".join(problems))
    batch = await ContentGenerator(get_llm()).generate(creq)
    return GenerateResponse(
        generated_at_iso=batch.generated_at_iso,
        rationale_en=batch.rationale_en,
        requested=creq.count,
        produced=len(batch.scenarios),
        scenarios=[
            GeneratedScenarioOut(
                id=s.id, domain=s.domain, title=s.title, cefr_target=s.cefr_target,
                ai_role=s.ai_role, can_do=s.can_do,
                key_expressions=s.key_expressions, opening_line=s.opening_line,
            )
            for s in batch.scenarios
        ],
    )
