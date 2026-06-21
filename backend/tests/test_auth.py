"""Stdlib-only verification of the auth layer.

Two layers covered:
  - JWT codec (HS256): round-trip, expiry, signature tampering, wrong secret,
    malformed tokens. Pure stdlib — no PyJWT dep.
  - Auth service: magic-link generation, one-time-use semantics, expiry, the
    "one generic error" property (verify returns None for any failure mode).
  - Dependency helper ``_learner_id_from_header``: bearer parsing + fallback.

The FastAPI Depends wiring is exercised in CI via the API smoke; here we
only test the pure helpers (no FastAPI / no pydantic import) so this whole
file runs stdlib-only.
"""
from __future__ import annotations

import datetime as dt
import unittest

from app.auth import jwt as jwt_codec
from app.auth.service import AuthService
from app.auth.store import InMemoryLearnerStore, InMemoryMagicLinkStore


# ── JWT codec ─────────────────────────────────────────────────────────
class JwtTest(unittest.TestCase):
    SECRET = "test-secret"

    def test_round_trip(self):
        token = jwt_codec.encode(sub="u1", secret=self.SECRET, ttl_seconds=60)
        claims = jwt_codec.decode(token, secret=self.SECRET)
        self.assertEqual(claims.sub, "u1")
        self.assertGreater(claims.exp, claims.iat)

    def test_expired_token_raises(self):
        # Issue at t=0, decode at t=100; ttl=10 -> expired.
        token = jwt_codec.encode(sub="u1", secret=self.SECRET, ttl_seconds=10, now=0)
        with self.assertRaises(jwt_codec.JwtExpired):
            jwt_codec.decode(token, secret=self.SECRET, now=100)

    def test_wrong_secret_rejected(self):
        token = jwt_codec.encode(sub="u1", secret=self.SECRET, ttl_seconds=60)
        with self.assertRaises(jwt_codec.JwtInvalid):
            jwt_codec.decode(token, secret="different-secret")

    def test_tampered_payload_rejected(self):
        token = jwt_codec.encode(sub="u1", secret=self.SECRET, ttl_seconds=60)
        header, payload, sig = token.split(".")
        # Flip a single byte in the payload.
        tampered = f"{header}.{payload[:-1] + ('A' if payload[-1] != 'A' else 'B')}.{sig}"
        with self.assertRaises(jwt_codec.JwtInvalid):
            jwt_codec.decode(tampered, secret=self.SECRET)

    def test_malformed_token_rejected(self):
        for bad in ("", "only-two.parts", "x.y", "not-base64!!.....stuff"):
            with self.assertRaises(jwt_codec.JwtError):
                jwt_codec.decode(bad, secret=self.SECRET)

    def test_empty_secret_at_encode_or_decode_is_an_error(self):
        with self.assertRaises(jwt_codec.JwtInvalid):
            jwt_codec.encode(sub="u1", secret="", ttl_seconds=60)
        token = jwt_codec.encode(sub="u1", secret=self.SECRET, ttl_seconds=60)
        with self.assertRaises(jwt_codec.JwtInvalid):
            jwt_codec.decode(token, secret="")


# ── Auth service: magic link ──────────────────────────────────────────
class _Clock:
    def __init__(self) -> None:
        self.now = dt.datetime(2026, 6, 10, 9, 0, tzinfo=dt.timezone.utc)

    def __call__(self) -> dt.datetime:
        return self.now


def _make_service(**overrides) -> AuthService:
    clock = _Clock()
    base = dict(
        learners=InMemoryLearnerStore(),
        links=InMemoryMagicLinkStore(),
        jwt_secret="test-secret",
        magic_link_ttl_seconds=900,
        jwt_ttl_seconds=3600,
        now_fn=clock,
    )
    base.update(overrides)
    svc = AuthService(**base)
    svc._clock = clock                            # convenience handle for tests
    return svc


class MagicLinkServiceTest(unittest.TestCase):
    def test_request_creates_learner_on_first_email(self):
        svc = _make_service()
        link = svc.request_magic_link("Jisoo@Example.com")
        self.assertTrue(link.token)
        self.assertEqual(link.email, "jisoo@example.com")
        # Same email reused -> existing learner returned (no second row).
        link2 = svc.request_magic_link("jisoo@example.com")
        self.assertEqual(link.learner_id, link2.learner_id)

    def test_verify_consumes_token_and_issues_jwt(self):
        svc = _make_service()
        link = svc.request_magic_link("u@example.com")
        result = svc.verify_and_issue_jwt(link.token)
        self.assertIsNotNone(result)
        learner, jwt_str = result
        self.assertEqual(learner.email, "u@example.com")
        claims = jwt_codec.decode(jwt_str, secret="test-secret")
        self.assertEqual(claims.sub, learner.id)

    def test_token_is_single_use(self):
        svc = _make_service()
        link = svc.request_magic_link("u@example.com")
        self.assertIsNotNone(svc.verify_and_issue_jwt(link.token))
        # Second consumption -> None (one generic miss).
        self.assertIsNone(svc.verify_and_issue_jwt(link.token))

    def test_expired_link_returns_none(self):
        svc = _make_service(magic_link_ttl_seconds=60)
        link = svc.request_magic_link("u@example.com")
        svc._clock.now += dt.timedelta(seconds=120)        # fast-forward past expiry
        self.assertIsNone(svc.verify_and_issue_jwt(link.token))

    def test_unknown_token_returns_none(self):
        self.assertIsNone(_make_service().verify_and_issue_jwt("totally-fake"))

    def test_invalid_email_raises(self):
        with self.assertRaises(ValueError):
            _make_service().request_magic_link("notanemail")


# ── Dependency helper ─────────────────────────────────────────────────
class DependencyHelperTest(unittest.TestCase):
    """Test the pure ``_learner_id_from_header`` without FastAPI.

    Requires pydantic for the Settings import — skips locally when absent.
    """

    def setUp(self):
        try:
            from app.auth.dependency import _learner_id_from_header
            from app.config import get_settings
        except ImportError as e:
            self.skipTest(f"pydantic not installed: {e}")
        self._extract = _learner_id_from_header
        # Reset settings cache and force a known secret for the test.
        import os
        os.environ["JWT_SECRET"] = "dep-secret"
        get_settings.cache_clear()
        self._get_settings = get_settings

    def tearDown(self):
        import os
        os.environ.pop("JWT_SECRET", None)
        self._get_settings.cache_clear()

    def test_missing_header_returns_none(self):
        self.assertIsNone(self._extract(None))
        self.assertIsNone(self._extract(""))

    def test_non_bearer_scheme_rejected(self):
        self.assertIsNone(self._extract("Basic abc:def"))
        self.assertIsNone(self._extract("bearer"))          # no token after scheme

    def test_valid_token_returns_subject(self):
        token = jwt_codec.encode(sub="learner-123", secret="dep-secret", ttl_seconds=60)
        self.assertEqual(self._extract(f"Bearer {token}"), "learner-123")

    def test_invalid_signature_returns_none(self):
        token = jwt_codec.encode(sub="learner-123", secret="other-secret", ttl_seconds=60)
        self.assertIsNone(self._extract(f"Bearer {token}"))


if __name__ == "__main__":
    unittest.main()
