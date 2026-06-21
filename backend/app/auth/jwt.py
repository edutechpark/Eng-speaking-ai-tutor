"""JWT (HS256) — stdlib only.

We avoid the extra dep (``pyjwt``) because what we need is small: encode
``{sub, iat, exp}`` with HMAC-SHA256, decode + verify signature + expiry.
Battle-tested algorithms via stdlib ``hmac.compare_digest`` keeps the
attack surface tiny and the install cost zero.

Token shape:
    base64url(header).base64url(payload).base64url(signature)
    header  = {"alg":"HS256","typ":"JWT"}
    payload = {"sub": "<learner_id>", "iat": <unix>, "exp": <unix>}
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Optional


class JwtError(Exception):
    """Base for all JWT failures (invalid format, bad signature, expired)."""


class JwtExpired(JwtError):
    pass


class JwtInvalid(JwtError):
    pass


@dataclass
class JwtClaims:
    sub: str        # subject — for us, the learner_id
    iat: int        # issued-at (unix seconds)
    exp: int        # expiry (unix seconds)


_HEADER = {"alg": "HS256", "typ": "JWT"}


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    padding = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + padding)


def encode(*, sub: str, secret: str, ttl_seconds: int, now: Optional[int] = None) -> str:
    """Build a signed JWT for ``sub`` valid for ``ttl_seconds``."""
    if not secret:
        raise JwtInvalid("JWT secret is empty")
    n = int(now if now is not None else time.time())
    payload = {"sub": sub, "iat": n, "exp": n + ttl_seconds}
    header_b64 = _b64url_encode(json.dumps(_HEADER, separators=(",", ":")).encode())
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def decode(token: str, *, secret: str, now: Optional[int] = None) -> JwtClaims:
    """Verify signature + expiry, return claims. Raises JwtError on any problem."""
    if not token:
        raise JwtInvalid("empty token")
    if not secret:
        raise JwtInvalid("JWT secret is empty")
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
    except ValueError as e:
        raise JwtInvalid("token must have 3 parts") from e

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        actual = _b64url_decode(sig_b64)
    except Exception as e:                                      # pragma: no cover
        raise JwtInvalid("signature not base64url") from e
    if not hmac.compare_digest(expected, actual):
        raise JwtInvalid("signature mismatch")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as e:                                      # pragma: no cover
        raise JwtInvalid("payload not valid JSON") from e

    sub = payload.get("sub")
    iat = payload.get("iat")
    exp = payload.get("exp")
    if not isinstance(sub, str) or not isinstance(iat, int) or not isinstance(exp, int):
        raise JwtInvalid("missing/invalid claims")

    n = int(now if now is not None else time.time())
    if n >= exp:
        raise JwtExpired(f"token expired at {exp}")

    return JwtClaims(sub=sub, iat=iat, exp=exp)
