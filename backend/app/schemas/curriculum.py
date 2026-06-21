"""Pydantic schemas for /api/curriculum/*."""
from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field


class MasteryRecordIn(BaseModel):
    scenario_id: str
    cefr: str
    score_avg: float = 0.0
    mastered: bool = False


class RecentPerformanceIn(BaseModel):
    sessions_last_7d: int = 0
    avg_minutes_per_session: float = 0.0
    avg_accuracy: float = 0.0
    avg_fluency: float = 0.0


class NextActivityRequest(BaseModel):
    learner_cefr: str = "A1"
    goal: str = "일상 생활영어 회화 자신감"
    mastery: List[MasteryRecordIn] = Field(default_factory=list)
    recent: RecentPerformanceIn = Field(default_factory=RecentPerformanceIn)
    due_srs_count: int = 0
    completed_scenario_ids: List[str] = Field(default_factory=list)


class NextActivityResponse(BaseModel):
    domain: int
    scenario_id: str
    target_cefr: str
    rationale_ko: str
    include_srs_review: bool
    estimated_minutes: int
