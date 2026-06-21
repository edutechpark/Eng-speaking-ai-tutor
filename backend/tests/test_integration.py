"""End-to-end HTTP integration tests via FastAPI ``TestClient``.

These run the REAL middleware stack — security headers, CORS, rate-limit,
body-size cap, auth dependency, JSON error envelope — that the FakeLLM
unit tests bypass. Each test goes through ``starlette.testclient`` which
makes an actual ASGI roundtrip, so any wiring bug between routes,
middlewares, or exception handlers surfaces here.

The whole file gracefully skips when any of (fastapi, pydantic, httpx) is
missing locally; CI has them.

The ``LLMClient`` dependency is replaced with a tiny fake so we can hit
agent code paths without an Anthropic key. Stores are reset between tests
so cohort/SRS/etc. state doesn't leak.
"""
from __future__ import annotations

import unittest


def _setup_or_skip():
    """Import + assemble the app under test. Skip the class if any dep missing."""
    try:
        from fastapi.testclient import TestClient                       # noqa: F401
        import httpx                                                    # noqa: F401
        # Force a known-good auth secret + permissive CORS so tests are
        # deterministic regardless of the host's environment.
        import os
        os.environ["JWT_SECRET"] = "integration-test-secret"
        os.environ["CORS_ORIGINS"] = "http://localhost:5173"
        os.environ["EXPOSE_MAGIC_LINK_TOKEN"] = "true"
        os.environ["APP_ENV"] = "dev"
        os.environ["STORAGE_BACKEND"] = "memory"
        os.environ["EMAIL_PROVIDER"] = "console"
        # Bump rate limit so a fast test loop doesn't trigger 429 unintentionally.
        os.environ["RATE_LIMIT_PER_IP"] = "10000"

        # Important: clear any cached settings/deps from prior tests in the run.
        from app.config import get_settings
        get_settings.cache_clear()
        from app import deps
        for fn in (
            deps.get_llm, deps.get_orchestrator, deps.get_feedback_runner,
            deps.get_placement_store, deps.get_mastery_store,
            deps.get_srs_store, deps.get_srs_agent,
            deps.get_analytics_store, deps.get_analytics_agent,
            deps.get_push_store, deps.get_push_sender,
            deps.get_learner_store, deps.get_magic_link_store,
            deps.get_auth_service, deps.get_email_sender,
        ):
            try:
                fn.cache_clear()
            except AttributeError:
                pass
    except ImportError as e:
        raise unittest.SkipTest(f"integration deps not installed: {e}")
    from app.main import app
    from fastapi.testclient import TestClient
    return TestClient(app)


def _inject_fake_llm():
    """Replace get_llm() with a fake that returns canned text per call site."""
    from app import deps
    from app.llm.client import LLMResponse

    class _FakeLLM:
        async def complete(self, **kw):
            # Conversation Partner gets a warm reply; everything else can use
            # the same text — Error Correction will parse it as zero errors.
            return LLMResponse(text="Hi there! Nice to meet you.", model="fake")

    deps.get_llm.cache_clear()
    deps.get_orchestrator.cache_clear()
    deps.get_feedback_runner.cache_clear()
    deps.get_srs_agent.cache_clear()
    deps.get_analytics_agent.cache_clear()
    deps.get_auth_service.cache_clear()

    # Monkey-patch the singleton — agents read deps.get_llm() lazily.
    deps.get_llm.__wrapped__.__globals__["ClaudeClient"]   # accessibility check
    deps._fake_llm_singleton = _FakeLLM()                  # type: ignore[attr-defined]
    deps.get_llm.__wrapped__ = lambda: deps._fake_llm_singleton  # type: ignore[attr-defined]


# ── Health probes ─────────────────────────────────────────────────────
class HealthEndpointsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = _setup_or_skip()

    def test_healthz_shape_and_status(self):
        r = self.client.get("/healthz")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        for k in ("status", "app_env", "stt_active", "tts_active",
                  "pronunciation_active"):
            self.assertIn(k, body)
        self.assertEqual(body["status"], "ok")

    def test_readyz_shape(self):
        r = self.client.get("/readyz")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("ready", body)
        self.assertIn("checks", body)
        # All-stub providers + memory backend ⇒ ready True.
        self.assertTrue(body["ready"])

    def test_security_headers_attached_to_every_response(self):
        r = self.client.get("/healthz")
        for header in ("X-Content-Type-Options", "X-Frame-Options",
                       "Referrer-Policy", "Permissions-Policy"):
            self.assertIn(header, r.headers)
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")
        # Mic explicitly allowed (we're a voice-first app).
        self.assertIn("microphone=(self)", r.headers["Permissions-Policy"])


# ── Auth round-trip ────────────────────────────────────────────────────
class AuthRoundTripTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = _setup_or_skip()

    def test_request_then_verify_then_me(self):
        # 1. Request magic link — dev mode returns the token inline.
        r1 = self.client.post("/api/auth/request-magic-link",
                              json={"email": "alice@example.com"})
        self.assertEqual(r1.status_code, 200, r1.text)
        token = r1.json()["dev_token"]
        self.assertTrue(token)

        # 2. Verify the token → get a JWT back.
        r2 = self.client.post("/api/auth/verify", json={"token": token})
        self.assertEqual(r2.status_code, 200, r2.text)
        jwt = r2.json()["jwt"]
        learner_email = r2.json()["learner"]["email"]
        self.assertEqual(learner_email, "alice@example.com")

        # 3. /me returns the learner when Authorization is sent.
        r3 = self.client.get("/api/auth/me",
                             headers={"Authorization": f"Bearer {jwt}"})
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(r3.json()["learner"]["email"], "alice@example.com")

        # 4. Without the header /me returns null learner (backward compat).
        r4 = self.client.get("/api/auth/me")
        self.assertEqual(r4.status_code, 200)
        self.assertIsNone(r4.json()["learner"])

    def test_invalid_token_returns_one_generic_401(self):
        r = self.client.post("/api/auth/verify", json={"token": "not-a-token"})
        self.assertEqual(r.status_code, 401)
        body = r.json()
        # Must be our canonical envelope shape — not Starlette's raw form.
        self.assertIn("error", body)
        self.assertIn("detail", body)
        self.assertIn("trace_id", body)


# ── Error envelope (consistency across status codes) ──────────────────
class ErrorEnvelopeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = _setup_or_skip()

    def test_404_uses_canonical_envelope(self):
        r = self.client.post("/api/conversation/turn",
                             json={"scenario_id": "d99_does_not_exist",
                                   "user_text": "hi"})
        self.assertEqual(r.status_code, 404)
        body = r.json()
        self.assertEqual(body["error"], "not_found")
        self.assertIn("trace_id", body)

    def test_422_validation_error_envelope(self):
        # Missing required field 'user_text' triggers pydantic validation.
        r = self.client.post("/api/conversation/turn",
                             json={"scenario_id": "d1_first_meeting"})
        self.assertEqual(r.status_code, 422)
        body = r.json()
        self.assertEqual(body["error"], "validation_error")
        self.assertTrue(body["detail"])


# ── Body size cap ──────────────────────────────────────────────────────
class BodyLimitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = _setup_or_skip()

    def test_413_when_request_exceeds_max(self):
        # Synthesize a body larger than the default 2 MiB cap. We don't
        # actually send 2 MB — declaring Content-Length above the cap is
        # enough; the middleware short-circuits before reading the body.
        oversized = "x" * (3 * 1024 * 1024)
        r = self.client.post(
            "/api/conversation/turn",
            content=oversized.encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(r.status_code, 413)
        body = r.json()
        self.assertEqual(body["error"], "payload_too_large")


# ── Scenario catalog (no auth required) ───────────────────────────────
class ScenarioCatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = _setup_or_skip()

    def test_returns_all_five_domains(self):
        r = self.client.get("/api/conversation/scenarios")
        self.assertEqual(r.status_code, 200)
        domains = r.json()["domains"]
        self.assertEqual({d["number"] for d in domains}, {1, 2, 3, 4, 5})
        # Spot-check a scenario from domain 4 is present.
        ids = [s["id"] for d in domains for s in d["scenarios"]]
        self.assertIn("d4_hotel_checkin", ids)


# ── Survey + analytics flow (one event reaches the store) ─────────────
class SurveyFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = _setup_or_skip()

    def test_survey_records_an_analytics_event(self):
        # Before: anon learner has no AFFECTIVE_SURVEY events.
        from app.analytics.schema import EventType
        from app.deps import get_analytics_store
        get_analytics_store().__init__()    # reset in-memory store
        r = self.client.post("/api/survey/affective",
                             json={"confidence": 4, "note": "feeling good"})
        self.assertEqual(r.status_code, 200, r.text)
        evs = get_analytics_store().list(
            "anon", event_type=EventType.AFFECTIVE_SURVEY,
        )
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0].payload["confidence"], 4)


# ── Push subscribe / unsubscribe (auth-derived learner_id wins) ───────
class PushSubscribeAuthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = _setup_or_skip()

    def _login(self, email: str) -> str:
        r = self.client.post("/api/auth/request-magic-link", json={"email": email})
        token = r.json()["dev_token"]
        return self.client.post("/api/auth/verify",
                                json={"token": token}).json()["jwt"]

    def test_subscribe_uses_jwt_learner_not_body_value(self):
        from app.deps import get_push_store
        get_push_store().__init__()                          # reset
        jwt = self._login("push-user@example.com")
        r = self.client.post(
            "/api/push/subscribe",
            headers={"Authorization": f"Bearer {jwt}"},
            json={"endpoint": "https://push.example/abc",
                  "keys": {"p256dh": "p", "auth": "a"}},
        )
        self.assertEqual(r.status_code, 200, r.text)
        # The auth dep overrides any body-provided learner_id, so the
        # subscription must be keyed under the JWT subject (NOT "anon").
        all_subs = get_push_store().all_subscriptions()
        self.assertEqual(len(all_subs), 1)
        self.assertNotEqual(all_subs[0].learner_id, "anon")
        self.assertTrue(all_subs[0].learner_id)


if __name__ == "__main__":
    unittest.main()
