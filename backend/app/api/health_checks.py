"""Pure readiness-check helpers.

Kept FastAPI-free so the helpers can be unit-tested with stdlib only. The
actual FastAPI route lives in ``app/api/health.py``.
"""
from __future__ import annotations

from typing import Any, Dict


def check_db(settings) -> Dict[str, Any]:
    """SELECT 1 against the configured backend; ``memory`` short-circuits OK."""
    if settings.storage_backend == "memory":
        return {"name": "db", "ok": True, "detail": "memory backend (no DB to ping)"}
    try:
        from sqlalchemy import text

        from app.storage.engine import get_engine
        engine, _ = get_engine(settings.storage_backend, settings.database_url)
        if engine is None:
            return {"name": "db", "ok": False, "detail": "engine not built"}
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"name": "db", "ok": True,
                "detail": f"{settings.storage_backend} reachable"}
    except Exception as e:                          # pragma: no cover - integration
        return {"name": "db", "ok": False, "detail": str(e)[:200]}


def check_provider(name: str, configured: str, active_class: str) -> Dict[str, Any]:
    """Real-provider misconfig detector.

    ``stt_provider=deepgram`` but ``stt_active=StubSTT`` means the factory
    silently fell back to a stub (missing credentials, usually). That's
    fine in dev — caught in prod via this check before traffic hits.
    """
    if configured == "stub":
        return {"name": name, "ok": True, "detail": "stub (no real provider)"}
    if active_class.startswith("Stub"):
        return {
            "name": name, "ok": False,
            "detail": f"configured {configured!r} but using {active_class} "
                      "(missing credentials?)",
        }
    return {"name": name, "ok": True, "detail": f"{active_class} active"}
