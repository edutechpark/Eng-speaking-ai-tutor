"""Analytics event store — append-only, per-learner indexed.

Phase 1 in-memory. Maps cleanly to ``db/schema.sql:analytics_event`` in
Phase 2 — the dataclass fields match the table columns 1:1.
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Dict, List, Optional, Protocol

from app.analytics.schema import AnalyticsEvent, EventType


class AnalyticsStore(Protocol):
    def append(self, event: AnalyticsEvent) -> None: ...
    def list(
        self, learner_id: str, *,
        since: Optional[datetime] = None,
        event_type: Optional[EventType] = None,
    ) -> List[AnalyticsEvent]: ...
    def iter_all(self) -> List[AnalyticsEvent]: ...


class InMemoryAnalyticsStore:
    def __init__(self) -> None:
        self._by_learner: Dict[str, List[AnalyticsEvent]] = {}
        self._lock = threading.Lock()

    def append(self, event: AnalyticsEvent) -> None:
        with self._lock:
            self._by_learner.setdefault(event.learner_id, []).append(event)

    def list(
        self, learner_id: str, *,
        since: Optional[datetime] = None,
        event_type: Optional[EventType] = None,
    ) -> List[AnalyticsEvent]:
        events = self._by_learner.get(learner_id, [])
        if since is not None:
            events = [e for e in events if e.ts >= since]
        if event_type is not None:
            events = [e for e in events if e.event_type == event_type]
        return list(events)

    def iter_all(self) -> List[AnalyticsEvent]:
        """Cohort-aggregation hot path — used by ``scripts/metrics.py``.
        Streams every event across every learner."""
        return [e for evs in self._by_learner.values() for e in evs]
