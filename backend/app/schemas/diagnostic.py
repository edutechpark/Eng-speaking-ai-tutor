"""Pydantic schemas for the diagnostic placement API."""
from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel


class ProbeView(BaseModel):
    id: str
    cefr_target: str
    skill: str
    prompt_en: str
    instruction_ko: str


class StartResponse(BaseModel):
    session_id: str
    probe: ProbeView
    total_probes: int


class RespondRequest(BaseModel):
    session_id: str
    probe_id: str
    text: str


class RespondResponse(BaseModel):
    next_probe: Optional[ProbeView] = None
    estimate: Optional[Dict[str, Any]] = None     # present only on the final response
    remaining: int
