"""Deep readiness probe — /readyz.

Separated from /healthz so orchestrators can use the two correctly:
  /healthz  — liveness. Cheap (no I/O). 200 means "process responsive."
  /readyz   — readiness. Does a real DB roundtrip and inspects every voice
              provider class. ``ready: true`` means the instance can serve
              traffic; partial degradation reports ``ready: false`` with
              the failing component named (still returns 200 — orchestrators
              want a stable status code).

Pure check helpers live in ``health_checks.py`` so they unit-test without
pulling FastAPI into the test graph.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

from fastapi import APIRouter

from app.api.health_checks import check_db, check_provider
from app.config import get_settings

log = logging.getLogger("api.health")

router = APIRouter(tags=["health"])


@router.get("/readyz")
async def readyz() -> Dict[str, Any]:
    """Deep readiness — DB roundtrip + voice provider sanity."""
    from app.deps import get_pronunciation, get_stt, get_tts

    s = get_settings()
    checks: List[Dict[str, Any]] = [
        check_db(s),
        check_provider("stt", s.stt_provider, type(get_stt()).__name__),
        check_provider("tts", s.tts_provider, type(get_tts()).__name__),
        check_provider("pronunciation", s.pronunciation_provider,
                       type(get_pronunciation()).__name__),
    ]
    ready = all(c["ok"] for c in checks)
    if not ready:
        failing = [c["name"] for c in checks if not c["ok"]]
        log.warning("readyz.degraded", extra={"data": {"failing": failing}})
    return {"ready": ready, "app_env": s.app_env, "checks": checks}
