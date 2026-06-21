"""FastAPI dependency — ``current_learner_id`` extracted from JWT.

Backward-compat behavior: when the ``Authorization`` header is missing or
the JWT is invalid/expired, the dependency returns ``ANON_LEARNER_ID``
instead of raising. This lets the existing demo / unauthenticated flows
keep working while real users opt into auth.

Endpoints that should be strictly authenticated can use
``require_learner_id`` instead, which raises 401 in those cases.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import Header, HTTPException, status

from app.auth import jwt as jwt_codec
from app.config import get_settings

log = logging.getLogger("auth.dependency")

ANON_LEARNER_ID = "anon"


def _learner_id_from_header(authorization: Optional[str]) -> Optional[str]:
    """Pure helper — returns the verified ``sub`` or None if not auth'd."""
    if not authorization:
        return None
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1]
    s = get_settings()
    if not s.jwt_secret:
        # No secret configured -> auth disabled; treat as unauthenticated.
        return None
    try:
        claims = jwt_codec.decode(token, secret=s.jwt_secret)
    except jwt_codec.JwtError:
        return None
    return claims.sub


def current_learner_id(authorization: Optional[str] = Header(default=None)) -> str:
    """Return the JWT subject, or ``"anon"`` if missing/invalid."""
    return _learner_id_from_header(authorization) or ANON_LEARNER_ID


def require_learner_id(authorization: Optional[str] = Header(default=None)) -> str:
    """Strict variant — raises 401 when not authenticated."""
    lid = _learner_id_from_header(authorization)
    if lid is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return lid
