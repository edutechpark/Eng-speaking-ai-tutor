"""Subscription store — Phase 1 in-memory; Phase 2 Postgres.

Same Protocol-shaped pattern as the other 5 stores in the project. The
endpoint URL is the unique key per learner (one row per browser/device).
"""
from __future__ import annotations

import threading
from typing import Dict, List, Protocol

from app.push.schema import PushSubscription


class PushStore(Protocol):
    def upsert(self, sub: PushSubscription) -> None: ...
    def remove(self, learner_id: str, endpoint: str) -> bool: ...
    def list_for(self, learner_id: str) -> List[PushSubscription]: ...
    def all_subscriptions(self) -> List[PushSubscription]: ...


class InMemoryPushStore:
    def __init__(self) -> None:
        # learner_id -> endpoint -> PushSubscription
        self._by_learner: Dict[str, Dict[str, PushSubscription]] = {}
        self._lock = threading.Lock()

    def upsert(self, sub: PushSubscription) -> None:
        with self._lock:
            self._by_learner.setdefault(sub.learner_id, {})[sub.endpoint] = sub

    def remove(self, learner_id: str, endpoint: str) -> bool:
        with self._lock:
            by_endpoint = self._by_learner.get(learner_id, {})
            return by_endpoint.pop(endpoint, None) is not None

    def list_for(self, learner_id: str) -> List[PushSubscription]:
        return list(self._by_learner.get(learner_id, {}).values())

    def all_subscriptions(self) -> List[PushSubscription]:
        return [
            sub
            for by_endpoint in self._by_learner.values()
            for sub in by_endpoint.values()
        ]
