"""Mastery store — Phase 1 in-memory; Phase 2 SQLAlchemy.

Lets Agent 5 (Curriculum/Path) ask "what has this learner done?" without
coupling to a DB. ``record`` is called by Agent 10 (Assessment) when it
judges a Can-Do; for Phase 1 we expose it so tests/seeders can populate state.
"""
from __future__ import annotations

import threading
from typing import Dict, List, Protocol

from app.curriculum.schema import MasteryRecord


class MasteryStore(Protocol):
    def record(self, learner_id: str, rec: MasteryRecord) -> None: ...
    def list(self, learner_id: str) -> List[MasteryRecord]: ...
    def completed_scenario_ids(self, learner_id: str) -> List[str]: ...
    def iter_all(self) -> List[MasteryRecord]: ...


class InMemoryMasteryStore:
    def __init__(self) -> None:
        self._by_learner: Dict[str, Dict[str, MasteryRecord]] = {}
        self._lock = threading.Lock()

    def record(self, learner_id: str, rec: MasteryRecord) -> None:
        with self._lock:
            self._by_learner.setdefault(learner_id, {})[rec.scenario_id] = rec

    def list(self, learner_id: str) -> List[MasteryRecord]:
        return list(self._by_learner.get(learner_id, {}).values())

    def completed_scenario_ids(self, learner_id: str) -> List[str]:
        # "Completed" = attempted enough to have a verdict (mastered or not).
        return list(self._by_learner.get(learner_id, {}).keys())

    def iter_all(self) -> List[MasteryRecord]:
        """Cohort-aggregation hot path — see ``app.analytics.cohort``."""
        return [r for by_scen in self._by_learner.values() for r in by_scen.values()]
