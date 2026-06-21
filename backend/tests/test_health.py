"""Stdlib-only verification of the readiness probe's pure helpers.

Full HTTP wiring is exercised in CI via the existing tests + manual smoke;
here we lock down the logic that decides ``ready`` vs ``degraded``:

  - ``_check_db`` short-circuits on memory backend (no DB to ping).
  - ``_check_provider`` reports DEGRADED when ``stt_provider=deepgram`` but
    the active class is ``StubSTT`` (silent fallback caught by ops, not
    discovered when the first learner hits production with a 500).
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from app.api.health_checks import check_db as _check_db, check_provider as _check_provider


# ── _check_db ────────────────────────────────────────────────────────
class CheckDbTest(unittest.TestCase):
    def test_memory_backend_short_circuits_ok(self):
        s = SimpleNamespace(storage_backend="memory", database_url="")
        result = _check_db(s)
        self.assertTrue(result["ok"])
        self.assertEqual(result["name"], "db")
        self.assertIn("memory", result["detail"])

    def test_sqlite_in_memory_can_be_pinged(self):
        try:
            import sqlalchemy  # noqa: F401
        except ImportError as e:
            self.skipTest(f"SQLAlchemy not installed: {e}")
        from app.storage.engine import reset_for_tests
        reset_for_tests()
        s = SimpleNamespace(storage_backend="sqlite",
                            database_url="sqlite:///:memory:")
        result = _check_db(s)
        # Engine is built lazily on first call — should now report ok.
        self.assertTrue(result["ok"], msg=str(result))
        self.assertIn("sqlite", result["detail"])
        reset_for_tests()


# ── _check_provider ──────────────────────────────────────────────────
class CheckProviderTest(unittest.TestCase):
    def test_stub_configured_is_always_ok(self):
        # Operator chose stub on purpose — not a misconfig.
        result = _check_provider("stt", configured="stub", active_class="StubSTT")
        self.assertTrue(result["ok"])
        self.assertEqual(result["name"], "stt")

    def test_real_provider_with_real_active_is_ok(self):
        result = _check_provider("stt",
                                 configured="deepgram", active_class="DeepgramSTT")
        self.assertTrue(result["ok"])
        self.assertIn("DeepgramSTT", result["detail"])

    def test_real_provider_with_stub_active_is_degraded(self):
        """The signal we most want from /readyz: silent fallback caught."""
        result = _check_provider("tts",
                                 configured="elevenlabs", active_class="StubTTS")
        self.assertFalse(result["ok"])
        self.assertIn("elevenlabs", result["detail"])
        self.assertIn("StubTTS", result["detail"])

    def test_pronunciation_misconfig_detected(self):
        result = _check_provider("pronunciation",
                                 configured="azure",
                                 active_class="StubPronunciation")
        self.assertFalse(result["ok"])
        self.assertIn("credentials", result["detail"].lower())


if __name__ == "__main__":
    unittest.main()
