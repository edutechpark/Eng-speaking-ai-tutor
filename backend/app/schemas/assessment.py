"""Pydantic schemas for /api/session/*."""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class TurnRecordIn(BaseModel):
    learner_text: str
    pronunciation_avg: Optional[float] = None


class FinishSessionRequest(BaseModel):
    learner_id: str = "anon"
    scenario_id: str
    turns: List[TurnRecordIn] = Field(default_factory=list)
    used_expressions: List[str] = Field(default_factory=list)


class MasteryVerdictResponse(BaseModel):
    scenario_id: str
    cefr_target: str
    scores: dict                       # { task, accuracy, fluency, pronunciation }
    mastered: bool
    missing: List[str]
    rationale_ko: str
    next_check_after_days: int
