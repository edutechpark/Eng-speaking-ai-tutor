"""Cohort-level metrics aggregator.

These are the headline KPIs from DEVELOPMENT_PLAN §10:
  ① 7-day / 30-day retention
  ② Daily average speaking time
  ③ Domain mastery rate
  ④ Pronunciation / fluency improvement deltas       (← partially via avg_score)
  ⑤ Self-reported anxiety reduction                  (← AFFECTIVE_SURVEY trend)

All functions are pure projections — they take iterables of events / mastery
records and a ``now`` timestamp so tests are deterministic and so the same
code can backfill a historical "your week in review" later.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Set, Tuple

from app.analytics.schema import AnalyticsEvent, EventType
from app.curriculum.schema import MasteryRecord


def _floor_day(dt: datetime) -> datetime:
    return datetime(dt.year, dt.month, dt.day, tzinfo=dt.tzinfo or timezone.utc)


# ── Active learners ───────────────────────────────────────────────────
def unique_active_learners(events: Iterable[AnalyticsEvent], days: int,
                           *, now: datetime) -> int:
    """Distinct learner_ids with ANY event in the last ``days`` days."""
    since = now - timedelta(days=days)
    return len({e.learner_id for e in events if e.ts >= since})


# ── Retention (cohort-based) ──────────────────────────────────────────
@dataclass
class RetentionPoint:
    """Of the learners whose *first* activity was N days ago, how many
    returned on day-D? ``base`` = the cohort size; ``returned`` = subset
    that came back on that day; ``rate`` is rounded to 3 decimals."""
    cohort_size: int
    returned: int
    rate: float


def retention_curve(
    events: Iterable[AnalyticsEvent],
    *,
    cohort_age_days: int,            # e.g. 7 to evaluate the cohort first seen 7d ago
    measure_day_offset: int,         # e.g. 1 / 7 / 30 → D1/D7/D30 retention
    now: datetime,
) -> RetentionPoint:
    """Of learners first active ``cohort_age_days`` ago, how many returned
    on day ``measure_day_offset`` after that?

    "Active on day N" = had at least one event whose date == cohort_first_day + N.
    Standard product-analytics retention definition.
    """
    events = list(events)
    first_by_learner: Dict[str, datetime] = {}
    for e in events:
        d = _floor_day(e.ts)
        prior = first_by_learner.get(e.learner_id)
        if prior is None or d < prior:
            first_by_learner[e.learner_id] = d

    cohort_day = _floor_day(now - timedelta(days=cohort_age_days))
    cohort = {lid for lid, first in first_by_learner.items() if first == cohort_day}
    if not cohort:
        return RetentionPoint(0, 0, 0.0)

    target_day = cohort_day + timedelta(days=measure_day_offset)
    returned: Set[str] = set()
    for e in events:
        if e.learner_id in cohort and _floor_day(e.ts) == target_day:
            returned.add(e.learner_id)

    rate = round(len(returned) / len(cohort), 3)
    return RetentionPoint(cohort_size=len(cohort),
                          returned=len(returned), rate=rate)


# ── Engagement ────────────────────────────────────────────────────────
def avg_minutes_per_active_day(events: Iterable[AnalyticsEvent], days: int,
                               *, now: datetime) -> float:
    """Engagement intensity: total estimated minutes / distinct active days.

    Same proxy the dashboard uses: 0.5 min per turn + 1 min per session
    finish. Good enough to motivate; replaced by real session durations
    once we record them.
    """
    since = now - timedelta(days=days)
    events = [e for e in events if e.ts >= since]
    turns = sum(1 for e in events if e.event_type == EventType.TURN_COMPLETED)
    finishes = sum(1 for e in events if e.event_type == EventType.SESSION_FINISHED)
    active_days = len({_floor_day(e.ts) for e in events})
    if active_days == 0:
        return 0.0
    return round((turns * 0.5 + finishes * 1.0) / active_days, 2)


# ── Mastery ───────────────────────────────────────────────────────────
def domain_mastery_rate(records: Iterable[MasteryRecord]) -> Dict[int, float]:
    """For each domain (1..5), mastered_count / attempted_count.

    Both numerator and denominator are *per record* (one row per learner per
    scenario), so an active cohort dominates the result — what we want for
    a beta-phase pulse check.
    """
    from app.content.registry import DOMAINS
    by_id_to_domain = {s.id: d.number for d in DOMAINS for s in d.scenarios}
    attempted: Dict[int, int] = {d.number: 0 for d in DOMAINS}
    mastered: Dict[int, int] = {d.number: 0 for d in DOMAINS}
    for r in records:
        dnum = by_id_to_domain.get(r.scenario_id)
        if dnum is None:
            continue
        attempted[dnum] += 1
        if r.mastered:
            mastered[dnum] += 1
    return {
        d: round(mastered[d] / attempted[d], 3) if attempted[d] else 0.0
        for d in attempted
    }


# ── Anxiety / confidence trend ────────────────────────────────────────
def avg_confidence(events: Iterable[AnalyticsEvent], days: int,
                   *, now: datetime) -> Tuple[float, int]:
    """Average self-report confidence (1..5) over the last ``days`` days.

    Returns (mean, sample_size). Mean is 0.0 when no survey responses yet
    so callers can render a sensible "—" instead of NaN.
    """
    since = now - timedelta(days=days)
    scores: List[int] = []
    for e in events:
        if e.event_type != EventType.AFFECTIVE_SURVEY or e.ts < since:
            continue
        v = e.payload.get("confidence")
        if isinstance(v, int) and 1 <= v <= 5:
            scores.append(v)
    if not scores:
        return 0.0, 0
    return round(sum(scores) / len(scores), 2), len(scores)


# ── Cohort snapshot (composes the above for the CLI / a future endpoint) ─
@dataclass
class CohortSnapshot:
    generated_at_iso: str
    active_learners_1d: int
    active_learners_7d: int
    active_learners_30d: int
    minutes_per_active_day_7d: float
    domain_mastery_rate: Dict[int, float]
    confidence_7d: Tuple[float, int]
    confidence_30d: Tuple[float, int]
    d1_retention: RetentionPoint
    d7_retention: RetentionPoint
    d30_retention: RetentionPoint

    def to_dict(self) -> dict:
        return {
            "generated_at_iso": self.generated_at_iso,
            "active_learners": {
                "1d": self.active_learners_1d,
                "7d": self.active_learners_7d,
                "30d": self.active_learners_30d,
            },
            "minutes_per_active_day_7d": self.minutes_per_active_day_7d,
            "domain_mastery_rate": self.domain_mastery_rate,
            "confidence_7d": {
                "mean": self.confidence_7d[0], "n": self.confidence_7d[1],
            },
            "confidence_30d": {
                "mean": self.confidence_30d[0], "n": self.confidence_30d[1],
            },
            "retention": {
                "d1": {"cohort": self.d1_retention.cohort_size,
                       "returned": self.d1_retention.returned,
                       "rate": self.d1_retention.rate},
                "d7": {"cohort": self.d7_retention.cohort_size,
                       "returned": self.d7_retention.returned,
                       "rate": self.d7_retention.rate},
                "d30": {"cohort": self.d30_retention.cohort_size,
                        "returned": self.d30_retention.returned,
                        "rate": self.d30_retention.rate},
            },
        }


def build_snapshot(
    events: Iterable[AnalyticsEvent],
    records: Iterable[MasteryRecord],
    *, now: datetime,
) -> CohortSnapshot:
    events = list(events)
    records = list(records)
    return CohortSnapshot(
        generated_at_iso=now.isoformat(),
        active_learners_1d=unique_active_learners(events, 1, now=now),
        active_learners_7d=unique_active_learners(events, 7, now=now),
        active_learners_30d=unique_active_learners(events, 30, now=now),
        minutes_per_active_day_7d=avg_minutes_per_active_day(events, 7, now=now),
        domain_mastery_rate=domain_mastery_rate(records),
        confidence_7d=avg_confidence(events, 7, now=now),
        confidence_30d=avg_confidence(events, 30, now=now),
        d1_retention=retention_curve(events, cohort_age_days=1,
                                     measure_day_offset=1, now=now),
        d7_retention=retention_curve(events, cohort_age_days=7,
                                     measure_day_offset=7, now=now),
        d30_retention=retention_curve(events, cohort_age_days=30,
                                      measure_day_offset=30, now=now),
    )
