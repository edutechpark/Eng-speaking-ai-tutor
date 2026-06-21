"""Pydantic schemas for /api/survey/*."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class AffectiveSurveyRequest(BaseModel):
    """1–5 Likert self-report. Proxy for "anxiety reduction" — the headline
    KPI from DEVELOPMENT_PLAN §10. Surfaced once every N sessions so the
    series is regular enough to spot trends without becoming nagging."""
    confidence: int = Field(..., ge=1, le=5,
                            description="1 = 매우 불안, 5 = 매우 자신감 있음")
    note: Optional[str] = Field(default=None, max_length=280)


class AffectiveSurveyResponse(BaseModel):
    ok: bool = True
