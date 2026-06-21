"""Auth data model — Learner identity + magic-link tokens.

Keep small: identity == ``id`` (UUID-like) + ``email``. Profile fields the
rest of the system needs (CEFR, streak, etc.) stay in their own domain
modules — auth only owns *who* the learner is.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class Learner:
    id: str          # opaque — UUID hex in prod; deterministic for tests
    email: str
    created_at: dt.datetime


@dataclass(frozen=True)
class MagicLinkToken:
    token: str                      # opaque random string given to the user
    learner_id: str
    email: str
    issued_at: dt.datetime
    expires_at: dt.datetime
    consumed_at: dt.datetime | None = None     # None = unused; set on verify
