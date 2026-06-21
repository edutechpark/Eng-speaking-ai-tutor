"""Pydantic response model for /api/analytics/dashboard."""
from __future__ import annotations

from typing import List

from pydantic import BaseModel


class DomainProgressOut(BaseModel):
    number: int
    name: str
    total: int
    attempted: int
    mastered: int
    pct: int


class DashboardResponse(BaseModel):
    cefr_overall: str
    streak_days: int
    sessions_last_7d: int
    minutes_last_7d: float
    avg_score_last_7d: float
    srs_due_today: int
    weak_areas: List[str]
    mastery_by_domain: List[DomainProgressOut]
    insight_ko: str
