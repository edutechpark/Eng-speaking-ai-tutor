"""Pydantic schemas for /api/admin/contentgen/*."""
from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field


class GenerateRequest(BaseModel):
    domain: int = Field(..., ge=1, le=5)
    cefr: str
    count: int = Field(2, ge=1, le=10)
    can_do_hint: str = ""


class GeneratedScenarioOut(BaseModel):
    id: str
    domain: int
    title: str
    cefr_target: str
    ai_role: str
    can_do: str
    key_expressions: List[str]
    opening_line: str


class GenerateResponse(BaseModel):
    generated_at_iso: str
    rationale_en: str
    requested: int
    produced: int
    scenarios: List[GeneratedScenarioOut]
