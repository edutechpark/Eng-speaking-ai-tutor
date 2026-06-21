"""Curriculum/Path (Agent 5) data model.

The agent consumes ``LearningState`` (a snapshot of who the learner is and
what they've done lately) and produces ``NextActivity`` (one recommendation
with rationale). The schema is intentionally small — anything richer is
better expressed as additional fields here than as ad-hoc dict shapes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class MasteryRecord:
    """One Can-Do verdict for a (learner, scenario)."""
    scenario_id: str
    cefr: str
    score_avg: float            # 0..100 across attempts
    mastered: bool
    last_judged_iso: str = ""   # ISO timestamp; empty when unknown


@dataclass(frozen=True)
class RecentPerformance:
    """Rolling indicators used to gauge readiness for harder material."""
    sessions_last_7d: int = 0
    avg_minutes_per_session: float = 0.0
    avg_accuracy: float = 0.0   # 0..100
    avg_fluency: float = 0.0    # 0..100
    last_session_iso: str = ""


@dataclass
class LearningState:
    """Everything Curriculum/Path needs to recommend the next activity."""
    learner_cefr: str
    goal: str = "일상 생활영어 회화 자신감"
    mastery: List[MasteryRecord] = field(default_factory=list)
    recent: RecentPerformance = field(default_factory=RecentPerformance)
    due_srs_count: int = 0
    completed_scenario_ids: List[str] = field(default_factory=list)

    @property
    def is_cold_start(self) -> bool:
        return not self.mastery and not self.completed_scenario_ids


@dataclass
class NextActivity:
    domain: int
    scenario_id: str
    target_cefr: str
    rationale_ko: str
    include_srs_review: bool = False
    estimated_minutes: int = 7

    def to_dict(self) -> dict:
        return {
            "domain": self.domain,
            "scenario_id": self.scenario_id,
            "target_cefr": self.target_cefr,
            "rationale_ko": self.rationale_ko,
            "include_srs_review": self.include_srs_review,
            "estimated_minutes": self.estimated_minutes,
        }
