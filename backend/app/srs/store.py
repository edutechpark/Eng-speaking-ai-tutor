"""SRS store — Phase 1 in-memory; Phase 2 Postgres (db/schema.sql:srs_item).

The store is the single source of truth for review state. Scheduler functions
are pure; the store owns persistence + per-learner indexing.
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Dict, List, Optional, Protocol

from app.srs.schema import SrsItem


class SrsStore(Protocol):
    def upsert(self, item: SrsItem) -> SrsItem: ...
    def get(self, learner_id: str, expression: str) -> Optional[SrsItem]: ...
    def list(self, learner_id: str) -> List[SrsItem]: ...
    def due(self, learner_id: str, now: datetime, *, limit: int = 20) -> List[SrsItem]: ...
    def count_due(self, learner_id: str, now: datetime) -> int: ...


class InMemorySrsStore:
    def __init__(self) -> None:
        # learner_id -> expression -> SrsItem
        self._by_learner: Dict[str, Dict[str, SrsItem]] = {}
        self._lock = threading.Lock()

    def upsert(self, item: SrsItem) -> SrsItem:
        with self._lock:
            self._by_learner.setdefault(item.learner_id, {})[item.expression] = item
            return item

    def get(self, learner_id: str, expression: str) -> Optional[SrsItem]:
        return self._by_learner.get(learner_id, {}).get(expression)

    def list(self, learner_id: str) -> List[SrsItem]:
        return list(self._by_learner.get(learner_id, {}).values())

    def due(self, learner_id: str, now: datetime, *, limit: int = 20) -> List[SrsItem]:
        items = [i for i in self.list(learner_id) if i.due_at <= now]
        # Most-overdue first so chronic gaps surface before fresh items.
        items.sort(key=lambda i: i.due_at)
        return items[:limit]

    def count_due(self, learner_id: str, now: datetime) -> int:
        return sum(1 for i in self.list(learner_id) if i.due_at <= now)
