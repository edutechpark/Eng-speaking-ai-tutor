"""Pydantic response model for /api/motivation/today."""
from __future__ import annotations

from pydantic import BaseModel


class MotivationCardResponse(BaseModel):
    state: str
    tone: str                    # "ok" | "anxious" | "confident"
    encouragement_ko: str
    push_copy: str
    cta_label_ko: str
