"""Pure aggregator functions over the analytics event log.

These are the deterministic, testable building blocks. ``Agent 7`` composes
them and pairs the numbers with one Korean narrative sentence (LLM).

All functions accept ``now`` so tests are time-stable and so the same code can
backfill historical dashboards if we ever want a "your week in review".
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable, List

from app.analytics.schema import AnalyticsEvent, DomainProgress, EventType
from app.content.registry import DOMAINS
from app.curriculum.schema import MasteryRecord


def _floor_day(dt: datetime) -> datetime:
    return datetime(dt.year, dt.month, dt.day, tzinfo=dt.tzinfo or timezone.utc)


def streak_days(events: Iterable[AnalyticsEvent], *, now: datetime) -> int:
    """Consecutive calendar days (today backwards) with at least one event.

    Pedagogy: streaks are habit reinforcers. We treat "today" as either a day
    with activity or the start of a new streak — i.e. missing today doesn't
    immediately break a longer prior streak we count *up to yesterday*; we
    return whichever interpretation is longer so the UI surfaces effort fairly.
    """
    days_with_activity = {_floor_day(e.ts) for e in events}
    if not days_with_activity:
        return 0
    today = _floor_day(now)
    # Forward from today (best case) AND from yesterday (already-broken case) —
    # return the longer one, which is the "fair" streak the learner sees.
    return max(
        _count_back(today, days_with_activity),
        _count_back(today - timedelta(days=1), days_with_activity),
    )


def _count_back(start: datetime, days_with_activity: set) -> int:
    count = 0
    cursor = start
    while cursor in days_with_activity:
        count += 1
        cursor -= timedelta(days=1)
    return count


def sessions_last_n_days(events: Iterable[AnalyticsEvent], n: int, *, now: datetime) -> int:
    since = now - timedelta(days=n)
    return sum(
        1 for e in events
        if e.event_type == EventType.SESSION_FINISHED and e.ts >= since
    )


def minutes_last_n_days(events: Iterable[AnalyticsEvent], n: int, *, now: datetime) -> float:
    """Estimate practice minutes from turn count (~30s/turn) + finishes (~1min).

    Without explicit session timestamps the turn-count proxy is good enough
    to motivate ("you practiced 18 minutes this week!"). Replaced with real
    session durations once Postgres + session table land in Phase 2.
    """
    since = now - timedelta(days=n)
    turns = sum(
        1 for e in events
        if e.event_type == EventType.TURN_COMPLETED and e.ts >= since
    )
    finishes = sum(
        1 for e in events
        if e.event_type == EventType.SESSION_FINISHED and e.ts >= since
    )
    return turns * 0.5 + finishes * 1.0


def avg_score_last_n_days(events: Iterable[AnalyticsEvent], n: int, *, now: datetime) -> float:
    """Average of session_finish ``score_avg`` (0..100) across the window."""
    since = now - timedelta(days=n)
    scores = [
        float(e.payload.get("score_avg", 0))
        for e in events
        if e.event_type == EventType.SESSION_FINISHED
        and e.ts >= since
        and isinstance(e.payload.get("score_avg"), (int, float))
    ]
    return sum(scores) / len(scores) if scores else 0.0


def weak_areas(events: Iterable[AnalyticsEvent], *, now: datetime, top: int = 3) -> List[str]:
    """Top-K weakest labels from recent session_finish ``missing`` lists."""
    since = now - timedelta(days=30)
    counts: dict[str, int] = {}
    for e in events:
        if e.event_type != EventType.SESSION_FINISHED or e.ts < since:
            continue
        for item in e.payload.get("missing", []) or []:
            counts[str(item)] = counts.get(str(item), 0) + 1
    return [k for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])][:top]


def mastery_by_domain(records: Iterable[MasteryRecord]) -> List[DomainProgress]:
    """Per-domain progress against the static scenario catalog."""
    by_scenario = {r.scenario_id: r for r in records}
    rows: List[DomainProgress] = []
    for d in DOMAINS:
        attempted = mastered = 0
        for s in d.scenarios:
            rec = by_scenario.get(s.id)
            if rec is None:
                continue
            attempted += 1
            if rec.mastered:
                mastered += 1
        rows.append(DomainProgress(
            number=d.number, name=d.name,
            total=len(d.scenarios), attempted=attempted, mastered=mastered,
        ))
    return rows
