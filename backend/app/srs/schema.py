"""SRS data model — one expression-level review item per (learner, expression).

Rating values are the canonical 4-button scheme used by SuperMemo/Anki/FSRS:
  AGAIN — completely forgot, needs immediate re-exposure
  HARD  — recalled with significant effort
  GOOD  — recalled correctly with normal effort   (default success rating)
  EASY  — instant, effortless recall              (stretches the interval)
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


class Rating(str, enum.Enum):
    AGAIN = "again"
    HARD = "hard"
    GOOD = "good"
    EASY = "easy"


@dataclass
class SrsItem:
    learner_id: str
    expression: str
    scenario_id_origin: str          # which scenario surfaced this expression
    stability: float                 # days until recall probability drops to ~90%
    difficulty: float                # 0..1 — higher = the learner finds it harder
    reps: int                        # number of reviews completed (not counting the create-from-use)
    due_at: datetime                 # next review timestamp (UTC)
    created_at: datetime
    last_reviewed_at: Optional[datetime] = None
