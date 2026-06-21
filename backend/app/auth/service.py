"""Auth service — the boundary the API calls into.

  request_magic_link(email) -> MagicLinkToken
      Idempotent on email: looks up or creates the Learner, then issues a
      fresh time-bounded one-time-use token. Caller is responsible for
      delivering the token to the user (email provider in prod; log/return
      it directly in dev).

  verify_and_issue_jwt(token) -> (Learner, jwt_str)
      Consumes the magic-link token (one-time), returns the Learner plus a
      signed JWT the frontend stashes for subsequent API calls.

The service is intentionally tiny + injectable — stores and a ``now``
provider are passed in, so tests don't need to monkeypatch time.
"""
from __future__ import annotations

import datetime as dt
import logging
import secrets
import uuid
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

from app.auth import jwt as jwt_codec
from app.auth.schema import Learner, MagicLinkToken
from app.auth.store import LearnerStore, MagicLinkStore

log = logging.getLogger("auth.service")


def _now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


@dataclass
class AuthService:
    learners: LearnerStore
    links: MagicLinkStore
    jwt_secret: str
    magic_link_ttl_seconds: int = 15 * 60        # 15 minutes — typical
    jwt_ttl_seconds: int = 30 * 24 * 3600        # 30 days — "remember me" feel
    now_fn: Callable[[], dt.datetime] = _now_utc

    def request_magic_link(self, email: str) -> MagicLinkToken:
        email_norm = email.strip().lower()
        if "@" not in email_norm:
            raise ValueError("email must contain '@'")
        now = self.now_fn()
        learner = self.learners.get_by_email(email_norm)
        if learner is None:
            learner = Learner(
                id=uuid.uuid4().hex, email=email_norm, created_at=now,
            )
            self.learners.upsert(learner)
            log.info("auth.learner_created",
                     extra={"data": {"learner_id": learner.id}})
        link = MagicLinkToken(
            token=secrets.token_urlsafe(32),
            learner_id=learner.id, email=email_norm,
            issued_at=now,
            expires_at=now + dt.timedelta(seconds=self.magic_link_ttl_seconds),
        )
        self.links.put(link)
        return link

    def verify_and_issue_jwt(self, token: str) -> Optional[Tuple[Learner, str]]:
        """Returns (learner, jwt) on success; None when the link is
        invalid, consumed, or expired. Caller surfaces one generic error
        for any None — never tell the world which condition failed."""
        now = self.now_fn()
        link = self.links.consume(token, now=now)
        if link is None:
            return None
        learner = self.learners.get_by_id(link.learner_id)
        if learner is None:                         # pragma: no cover - shouldn't happen
            return None
        jwt_str = jwt_codec.encode(
            sub=learner.id, secret=self.jwt_secret,
            ttl_seconds=self.jwt_ttl_seconds,
            now=int(now.timestamp()),
        )
        return learner, jwt_str
