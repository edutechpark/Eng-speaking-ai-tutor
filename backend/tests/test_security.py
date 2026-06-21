"""Stdlib-only verification of the security layer.

We test the pure logic (header values, sliding window, body cap, env
validation, error envelope) directly. Integration of the middlewares with
FastAPI is exercised in CI via the full test suite + manual smoke; the
shapes we lock in here are what the integration depends on.
"""
from __future__ import annotations

import unittest

from types import SimpleNamespace

# ``validate_for_env`` is duck-typed against attribute access — we don't
# instantiate the pydantic ``Settings`` here so this test runs with stdlib only.
from app.security.body_limit import exceeds
from app.security.errors import _slug_for_status, error_envelope
from app.security.headers import build_security_headers
from app.security.rate_limit import SlidingWindowLimiter, client_ip


def _import_validator():
    """Import ``validate_for_env`` lazily so the rest of the test file runs
    even when pydantic isn't installed (stdlib-only CI image, etc.)."""
    from app.config import validate_for_env  # noqa: PLC0415 - intentional
    return validate_for_env


# ── Security headers ───────────────────────────────────────────────────
class SecurityHeadersTest(unittest.TestCase):
    def test_baseline_headers_always_present(self):
        h = build_security_headers(app_env="dev")
        for key in (
            "X-Content-Type-Options", "X-Frame-Options",
            "Referrer-Policy", "Permissions-Policy",
            "X-Permitted-Cross-Domain-Policies",
        ):
            self.assertIn(key, h)
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(h["X-Frame-Options"], "DENY")

    def test_microphone_allowed_for_voice_loop(self):
        # The product is voice-first; mic must be permitted on same-origin.
        h = build_security_headers(app_env="dev")
        self.assertIn("microphone=(self)", h["Permissions-Policy"])
        # Other surfaces should remain explicitly empty (= disabled).
        self.assertIn("camera=()", h["Permissions-Policy"])
        self.assertIn("geolocation=()", h["Permissions-Policy"])

    def test_hsts_only_in_prod(self):
        self.assertNotIn(
            "Strict-Transport-Security", build_security_headers(app_env="dev"),
        )
        self.assertIn(
            "Strict-Transport-Security", build_security_headers(app_env="prod"),
        )

    def test_csp_only_when_configured(self):
        self.assertNotIn(
            "Content-Security-Policy", build_security_headers(app_env="dev"),
        )
        h = build_security_headers(app_env="dev", csp="default-src 'self'")
        self.assertEqual(h["Content-Security-Policy"], "default-src 'self'")


# ── Body size limit ────────────────────────────────────────────────────
class BodyLimitTest(unittest.TestCase):
    def test_exceeds_handles_missing_and_within(self):
        self.assertFalse(exceeds(None, max_bytes=100))
        self.assertFalse(exceeds(100, max_bytes=100))
        self.assertFalse(exceeds(0, max_bytes=100))

    def test_exceeds_flags_oversized(self):
        self.assertTrue(exceeds(101, max_bytes=100))
        self.assertTrue(exceeds(2_000_000, max_bytes=1_000_000))


# ── Rate limit (sliding window) ────────────────────────────────────────
class SlidingWindowLimiterTest(unittest.TestCase):
    def test_within_budget_passes(self):
        lim = SlidingWindowLimiter(max_requests=3, window_seconds=10)
        for _ in range(3):
            self.assertTrue(lim.allow("ip-A", now=1000.0))

    def test_over_budget_blocked(self):
        lim = SlidingWindowLimiter(max_requests=3, window_seconds=10)
        for _ in range(3):
            lim.allow("ip-A", now=1000.0)
        self.assertFalse(lim.allow("ip-A", now=1000.5))

    def test_window_slides_old_hits_expire(self):
        lim = SlidingWindowLimiter(max_requests=2, window_seconds=10)
        lim.allow("ip-A", now=1000.0)
        lim.allow("ip-A", now=1001.0)
        # Both hits within window -> blocked.
        self.assertFalse(lim.allow("ip-A", now=1002.0))
        # Step past the window -> oldest hit expires, room for one more.
        self.assertTrue(lim.allow("ip-A", now=1011.5))

    def test_keys_are_isolated(self):
        lim = SlidingWindowLimiter(max_requests=1, window_seconds=10)
        self.assertTrue(lim.allow("ip-A", now=1000.0))
        self.assertTrue(lim.allow("ip-B", now=1000.0))   # different IP, own budget
        self.assertFalse(lim.allow("ip-A", now=1000.5))  # A is over

    def test_retry_after_zero_when_under_limit(self):
        lim = SlidingWindowLimiter(max_requests=3, window_seconds=10)
        self.assertEqual(lim.retry_after("ip-A", now=1000.0), 0.0)

    def test_retry_after_decreases_as_time_passes(self):
        lim = SlidingWindowLimiter(max_requests=1, window_seconds=10)
        lim.allow("ip-A", now=1000.0)
        self.assertAlmostEqual(lim.retry_after("ip-A", now=1003.0), 7.0)
        self.assertAlmostEqual(lim.retry_after("ip-A", now=1009.0), 1.0)

    def test_constructor_rejects_bad_args(self):
        with self.assertRaises(ValueError):
            SlidingWindowLimiter(max_requests=0, window_seconds=10)
        with self.assertRaises(ValueError):
            SlidingWindowLimiter(max_requests=10, window_seconds=0)


# ── client_ip extraction ───────────────────────────────────────────────
class ClientIpTest(unittest.TestCase):
    def test_prefers_x_forwarded_for_first_hop(self):
        scope = {"headers": [(b"x-forwarded-for", b"1.2.3.4, 10.0.0.1")],
                 "client": ("10.0.0.1", 12345)}
        self.assertEqual(client_ip(scope), "1.2.3.4")

    def test_falls_back_to_client_tuple(self):
        scope = {"headers": [], "client": ("203.0.113.7", 12345)}
        self.assertEqual(client_ip(scope), "203.0.113.7")

    def test_unknown_when_no_signal(self):
        self.assertEqual(client_ip({"headers": [], "client": None}), "unknown")


# ── Error envelope + status slugs ──────────────────────────────────────
class ErrorShapeTest(unittest.TestCase):
    def test_envelope_includes_trace_id_when_passed(self):
        env = error_envelope(error="x", detail="y", trace_id="abc")
        self.assertEqual(env, {"error": "x", "detail": "y", "trace_id": "abc"})

    def test_status_slugs_cover_common_codes(self):
        self.assertEqual(_slug_for_status(404), "not_found")
        self.assertEqual(_slug_for_status(413), "payload_too_large")
        self.assertEqual(_slug_for_status(422), "validation_error")
        self.assertEqual(_slug_for_status(429), "rate_limited")
        self.assertEqual(_slug_for_status(500), "internal_error")

    def test_unknown_status_gets_generic_slug(self):
        self.assertEqual(_slug_for_status(418), "http_418")


# ── Settings validation (prod gate) ───────────────────────────────────
def _settings(**overrides):
    """Duck-typed Settings stand-in: just attribute access + cors_origin_list.

    Avoids constructing the real pydantic Settings so this test runs even
    without pydantic installed.
    """
    base = dict(
        anthropic_api_key="sk-test",
        database_url="postgresql+asyncpg://t:t@db.example.com:5432/t",
        redis_url="redis://cache.example.com:6379/0",
        cors_origins="https://app.example.com",
        app_env="prod",
        stt_provider="stub", tts_provider="stub", pronunciation_provider="stub",
        deepgram_api_key="", elevenlabs_api_key="", azure_speech_key="",
    )
    base.update(overrides)
    ns = SimpleNamespace(**base)
    ns.cors_origin_list = [o.strip() for o in base["cors_origins"].split(",") if o.strip()]
    return ns


class SettingsValidationTest(unittest.TestCase):
    def setUp(self):
        # Import lazily so this whole test class is skipped cleanly if pydantic
        # somehow blocks the import — but in practice ``validate_for_env`` is
        # pure Python and the import works whenever pydantic-settings is present.
        try:
            self.validate = _import_validator()
        except ImportError as e:
            self.skipTest(f"pydantic-settings not installed: {e}")

    def test_dev_is_always_ok_even_with_stub_everywhere(self):
        # The default dev profile must run with stubs and no keys.
        self.assertEqual(self.validate(_settings(
            app_env="dev",
            anthropic_api_key="",
            database_url="postgresql://localhost/t",
            redis_url="redis://localhost/0",
            cors_origins="*",
        )), [])

    def test_prod_requires_anthropic_key(self):
        problems = self.validate(_settings(anthropic_api_key=""))
        self.assertTrue(any("ANTHROPIC_API_KEY" in p for p in problems))

    def test_prod_rejects_localhost_db(self):
        problems = self.validate(_settings(
            database_url="postgresql+asyncpg://tutor:tutor@localhost:5432/tutor"))
        self.assertTrue(any("DATABASE_URL" in p for p in problems))

    def test_prod_rejects_wildcard_cors(self):
        problems = self.validate(_settings(cors_origins="*"))
        self.assertTrue(any("CORS_ORIGINS" in p and "*" in p for p in problems))

    def test_prod_rejects_empty_cors(self):
        problems = self.validate(_settings(cors_origins=""))
        self.assertTrue(any("CORS_ORIGINS must be set" in p for p in problems))

    def test_prod_demands_keys_for_real_providers(self):
        problems = self.validate(_settings(
            stt_provider="deepgram", deepgram_api_key="",
            tts_provider="elevenlabs", elevenlabs_api_key="",
            pronunciation_provider="azure", azure_speech_key="",
        ))
        joined = "\n".join(problems)
        self.assertIn("DEEPGRAM_API_KEY", joined)
        self.assertIn("ELEVENLABS_API_KEY", joined)
        self.assertIn("AZURE_SPEECH_KEY", joined)


if __name__ == "__main__":
    unittest.main()
