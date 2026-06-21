"""Pydantic schemas for /api/srs/*."""
from __future__ import annotations

from typing import List

from pydantic import BaseModel


class DueItemOut(BaseModel):
    expression: str
    scenario_id_origin: str
    stability_days: float
    reps: int
    context_variation_en: str


class DueResponse(BaseModel):
    items: List[DueItemOut]
    count_due_total: int


class CountResponse(BaseModel):
    count_due: int


class ReviewRequest(BaseModel):
    learner_id: str = "anon"
    expression: str
    rating: str          # "again" | "hard" | "good" | "easy"


class ReviewResponse(BaseModel):
    expression: str
    reps: int
    stability_days: float
    next_review_in_days: float
