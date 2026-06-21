"""Analytics event + snapshot types.

The event log is append-only; aggregator functions are pure projections over
events + the other Phase 1 stores (Mastery, SRS). Keeping events
structure-light (typed enum + free-form payload) lets new emitters land
without schema migrations.
"""
from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List


class EventType(str, enum.Enum):
    TURN_COMPLETED = "turn_completed"           # one learner-tutor exchange
    SESSION_FINISHED = "session_finished"       # learner pressed "마무리"
    SRS_REVIEW = "srs_review"                   # one card rated
    PLACEMENT_DONE = "placement_done"           # CEFR estimate produced
    HINT_REQUESTED = "hint_requested"           # ZPD scaffold pulled
    AFFECTIVE_SURVEY = "affective_survey"       # 1-5 self-report confidence


@dataclass(frozen=True)
class AnalyticsEvent:
    id: str
    learner_id: str
    event_type: EventType
    ts: datetime
    payload: Dict[str, Any] = field(default_factory=dict)


def make_event(
    learner_id: str, event_type: EventType, *, ts: datetime, **payload,
) -> AnalyticsEvent:
    return AnalyticsEvent(
        id=uuid.uuid4().hex[:12],
        learner_id=learner_id,
        event_type=event_type,
        ts=ts,
        payload=payload,
    )


# ── Snapshot types returned by Agent 7 ────────────────────────────────
@dataclass
class DomainProgress:
    number: int
    name: str
    total: int
    attempted: int
    mastered: int

    @property
    def pct(self) -> int:
        return int(round(100 * self.mastered / self.total)) if self.total else 0


@dataclass
class DashboardSnapshot:
    cefr_overall: str
    streak_days: int
    sessions_last_7d: int
    minutes_last_7d: float
    avg_score_last_7d: float           # 0..100 (from session_finish events)
    srs_due_today: int
    weak_areas: List[str]              # top-K labels, KO
    mastery_by_domain: List[DomainProgress]
    insight_ko: str                    # 1-2 sentence LLM narrative

    def to_dict(self) -> dict:
        return {
            "cefr_overall": self.cefr_overall,
            "streak_days": self.streak_days,
            "sessions_last_7d": self.sessions_last_7d,
            "minutes_last_7d": round(self.minutes_last_7d, 1),
            "avg_score_last_7d": round(self.avg_score_last_7d, 1),
            "srs_due_today": self.srs_due_today,
            "weak_areas": list(self.weak_areas),
            "mastery_by_domain": [
                {"number": d.number, "name": d.name, "total": d.total,
                 "attempted": d.attempted, "mastered": d.mastered, "pct": d.pct}
                for d in self.mastery_by_domain
            ],
            "insight_ko": self.insight_ko,
        }
