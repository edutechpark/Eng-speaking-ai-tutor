"""Shared agent types. Pure dataclasses — no SDK/env imports (unit-testable)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.content.schema import Scenario
from app.llm.client import Message


@dataclass
class LearnerProfile:
    id: str
    cefr_overall: str = "A1"          # current estimated level
    native_language: str = "ko"
    goal: str = "일상 생활영어 회화 자신감"
    # Affective state estimate set by Motivation/Affective agent (Agent 8).
    affective_tone: str = "ok"        # "ok" | "anxious" | "confident"


# CEFR ladder used to compute the i+1 target level (Krashen input hypothesis).
_CEFR_LADDER = ["A1", "A2", "B1", "B2", "C1", "C2"]


def i_plus_one(level: str) -> str:
    """Return the level one step above ``level`` (capped), for comprehensible input."""
    try:
        idx = _CEFR_LADDER.index(level.upper())
    except ValueError:
        return "A2"
    return _CEFR_LADDER[min(idx + 1, len(_CEFR_LADDER) - 1)]


@dataclass
class TurnContext:
    learner: LearnerProfile
    scenario: Scenario
    history: List[Message] = field(default_factory=list)  # prior turns, oldest first
    user_text: str = ""                                   # current learner utterance
    # Optional STT confidence (0..1); low confidence -> ask to repeat instead of guessing.
    stt_confidence: Optional[float] = None
