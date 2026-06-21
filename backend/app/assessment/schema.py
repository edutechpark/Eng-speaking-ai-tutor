"""Assessment (Agent 10) data model.

Scenario-level Can-Do mastery — the sibling of Agent 6's expression-level
SRS. Both feed Curriculum.LearningState: SRS supplies due_srs_count, Assessment
supplies mastery records and completed_scenario_ids.

Rubric axes are CEFR-like 1..4 (not 0..100). 4 means "demonstrates the Can-Do
without prompting"; 3 means "demonstrates with minor lapses"; 2 "with help";
1 "unable yet". This matches typical SLA performance rubrics (ACTFL Can-Do
4-point rating).
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class RubricAxis(str, enum.Enum):
    TASK = "task"                   # did the learner accomplish the Can-Do?
    ACCURACY = "accuracy"           # grammar / word choice
    FLUENCY = "fluency"             # smoothness, hesitations, pace
    PRONUNCIATION = "pronunciation"  # comprehensibility


# Scores below this are treated as "not yet" on a given axis.
PASSING_AXIS_SCORE = 3
TASK_MASTERY_MIN = 4               # Bloom: task achievement is non-negotiable


@dataclass
class TurnRecord:
    """One learner turn within a session — minimal slice for grading."""
    learner_text: str
    pronunciation_avg: Optional[float] = None   # 0..100 from Azure; None if text-only


@dataclass
class SessionPerformance:
    """Everything Agent 10 needs to judge one session's Can-Do attempt."""
    scenario_id: str
    cefr_target: str
    can_do: str
    turns: List[TurnRecord] = field(default_factory=list)
    used_expressions: List[str] = field(default_factory=list)
    # Optional: prior verdicts for this scenario (for cross-context bonus).
    prior_mastery_attempts: int = 0


@dataclass
class MasteryVerdict:
    scenario_id: str
    cefr_target: str
    scores: Dict[str, int]                 # axis name -> 1..4
    mastered: bool
    missing: List[str] = field(default_factory=list)     # what's still weak
    rationale_ko: str = ""
    next_check_after_days: int = 3         # when to re-attempt for confirmation

    def to_dict(self) -> dict:
        return {
            "scenario_id": self.scenario_id,
            "cefr_target": self.cefr_target,
            "scores": dict(self.scores),
            "mastered": self.mastered,
            "missing": list(self.missing),
            "rationale_ko": self.rationale_ko,
            "next_check_after_days": self.next_check_after_days,
        }


def is_mastery(scores: Dict[str, int]) -> bool:
    """Pure threshold gate — applied AFTER the LLM's free-form judgment.

    Bloom mastery learning: a learner is "mastered" only if they actually
    completed the task (task >= TASK_MASTERY_MIN) AND every other dimension
    clears the passing bar (>= PASSING_AXIS_SCORE). The gate prevents the
    LLM from declaring mastery on a sympathetic vibe.
    """
    if scores.get(RubricAxis.TASK.value, 0) < TASK_MASTERY_MIN:
        return False
    for axis in RubricAxis:
        if axis == RubricAxis.TASK:
            continue
        if scores.get(axis.value, 0) < PASSING_AXIS_SCORE:
            return False
    return True
