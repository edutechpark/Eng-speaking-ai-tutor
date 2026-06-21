"""In-memory Learner + MagicLinkToken stores.

Follows the same Protocol + InMemory* pattern as the other 5 persistence
stores. Migrating to SQLAlchemy when auth ships in production is a single
round (CONTRIBUTING "Migrating a store to SQLAlchemy" template).
"""
from __future__ import annotations

import threading
from typing import Dict, List, Optional, Protocol

from app.auth.schema import Learner, MagicLinkToken


class LearnerStore(Protocol):
    def upsert(self, learner: Learner) -> Learner: ...
    def get_by_email(self, email: str) -> Optional[Learner]: ...
    def get_by_id(self, learner_id: str) -> Optional[Learner]: ...


class MagicLinkStore(Protocol):
    def put(self, link: MagicLinkToken) -> None: ...
    def consume(self, token: str, *, now) -> Optional[MagicLinkToken]: ...


class InMemoryLearnerStore:
    def __init__(self) -> None:
        self._by_email: Dict[str, Learner] = {}
        self._by_id: Dict[str, Learner] = {}
        self._lock = threading.Lock()

    def upsert(self, learner: Learner) -> Learner:
        with self._lock:
            self._by_email[learner.email.lower()] = learner
            self._by_id[learner.id] = learner
        return learner

    def get_by_email(self, email: str) -> Optional[Learner]:
        return self._by_email.get(email.lower())

    def get_by_id(self, learner_id: str) -> Optional[Learner]:
        return self._by_id.get(learner_id)


class InMemoryMagicLinkStore:
    """Tokens are one-time use AND time-bounded.

    ``consume`` returns the token (and marks it consumed) iff the token is
    known, not yet consumed, and not yet expired. All other cases return None
    so the API can return one generic "invalid or expired" message and not
    leak which condition failed.
    """

    def __init__(self) -> None:
        self._tokens: Dict[str, MagicLinkToken] = {}
        self._lock = threading.Lock()

    def put(self, link: MagicLinkToken) -> None:
        with self._lock:
            self._tokens[link.token] = link

    def consume(self, token: str, *, now) -> Optional[MagicLinkToken]:
        with self._lock:
            link = self._tokens.get(token)
            if link is None or link.consumed_at is not None:
                return None
            if now >= link.expires_at:
                return None
            # Mark consumed by replacing the immutable dataclass.
            from dataclasses import replace
            consumed = replace(link, consumed_at=now)
            self._tokens[token] = consumed
            return consumed

    # Test helper — not part of the Protocol.
    def _all(self) -> List[MagicLinkToken]:
        return list(self._tokens.values())
