"""Motivation/Affective (Agent 8) data model.

The system already has an ``affective_tone`` string parameter accepted by
Conversation Partner (Agent 1) and Error Correction (Agent 3). This schema
gives that parameter a principled source: the learner's recent activity
pattern (streak, dropoff, overwhelm) maps deterministically to one of six
states, and each state has a tone + encouragement + push copy.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Literal


# Tones accepted by Conversation Partner (Agent 1) — must match
# LearnerProfile.affective_tone values used in the prompt.
AffectiveTone = Literal["ok", "anxious", "confident"]


class AffectiveState(str, enum.Enum):
    """How the learner is doing right now, from activity patterns alone."""
    FIRST_DAY = "first_day"             # no history, gentle on-ramp
    STREAK_BUILDING = "streak_building" # active 1-2 days, building habit
    MOMENTUM = "momentum"               # 3+ day streak, in flow
    CONFIDENT = "confident"             # streak + high avg score
    STREAK_AT_RISK = "streak_at_risk"   # was active, today missed
    OVERWHELMED = "overwhelmed"         # SRS backlog or score dipping
    COMEBACK = "comeback"               # returning after >=7d gap


# Tone the system should adopt for each state.
TONE_BY_STATE: dict[AffectiveState, AffectiveTone] = {
    AffectiveState.FIRST_DAY:        "anxious",   # extra warm for first attempts
    AffectiveState.STREAK_BUILDING:  "ok",
    AffectiveState.MOMENTUM:         "ok",
    AffectiveState.CONFIDENT:        "confident",
    AffectiveState.STREAK_AT_RISK:   "ok",
    AffectiveState.OVERWHELMED:      "anxious",   # reduce affective filter
    AffectiveState.COMEBACK:         "anxious",   # don't shame returning learners
}


@dataclass
class MotivationCard:
    state: AffectiveState
    tone: AffectiveTone                 # feeds LearnerProfile.affective_tone
    encouragement_ko: str               # shown on the picker page
    push_copy: str                      # one-line reminder for PWA notifications
    cta_label_ko: str                   # short action button label

    def to_dict(self) -> dict:
        return {
            "state": self.state.value,
            "tone": self.tone,
            "encouragement_ko": self.encouragement_ko,
            "push_copy": self.push_copy,
            "cta_label_ko": self.cta_label_ko,
        }
