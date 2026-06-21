"""Pydantic request/response models for the conversation API."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class HistoryTurn(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class TextTurnRequest(BaseModel):
    scenario_id: str = Field(..., examples=["d1_first_meeting"])
    user_text: str
    cefr_overall: str = "A1"
    affective_tone: str = "ok"
    history: List[HistoryTurn] = Field(default_factory=list)


class TurnResponse(BaseModel):
    reply_text: str
    async_jobs: List[str]
    used_expressions: List[str]
    # Phase 1: deep feedback (error_report + pronunciation + srs_enqueued).
    # Always present for REST (single-shot); WS pushes it as a separate event.
    feedback: Optional[Dict[str, Any]] = None
    trace_id: str


# ── Scaffolding hint (Agent 1.suggest_followup) ─────────────────────────
class HintRequest(BaseModel):
    scenario_id: str
    cefr_overall: str = "A1"
    affective_tone: str = "ok"
    history: List[HistoryTurn] = Field(default_factory=list)


class HintResponse(BaseModel):
    level_1_word: str
    level_2_phrase: str
    level_3_model_sentence: str
    ko_note: str
