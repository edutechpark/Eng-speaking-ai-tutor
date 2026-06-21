"""FastAPI application entry point.

Run (from backend/):  uvicorn app.main:app --reload
Docs at /docs. Health at /healthz.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import (
    analytics, assessment, auth, contentgen, conversation, curriculum,
    diagnostic, health, motivation, push, srs, survey, ws,
)
from app.config import get_settings, validate_for_env
from app.logging_conf import configure_logging
from app.security.body_limit import BodyLimitMiddleware
from app.security.error_handlers import (
    http_exception_handler, unhandled_exception_handler,
    validation_exception_handler,
)
from app.security.headers import SecurityHeadersMiddleware
from app.security.rate_limit import RateLimitMiddleware, SlidingWindowLimiter

settings = get_settings()
configure_logging(settings.log_level)

# Fail loudly on misconfigured production environments (see config.py).
_problems = validate_for_env(settings)
if _problems:
    raise RuntimeError(
        "Invalid configuration for APP_ENV=prod:\n  - " + "\n  - ".join(_problems)
    )

app = FastAPI(title="English Conversation Tutor API", version="0.1.0")

# ── Middleware ordering matters: outermost runs first on the request and
#    last on the response. Starlette applies them in REVERSE add order, so
#    add bottom-up. Final stack (request order ➜ response order):
#      1. SecurityHeaders   — attach to every response.
#      2. CORS              — handle preflight before rate limit counts it.
#      3. RateLimit         — per-IP guard for /api/*.
#      4. BodyLimit         — reject oversized bodies before route runs.
app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_request_bytes)
app.add_middleware(
    RateLimitMiddleware,
    limiter=SlidingWindowLimiter(
        max_requests=settings.rate_limit_per_ip,
        window_seconds=settings.rate_limit_window_seconds,
    ),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    # Tighten from the previous wildcard — only methods we actually serve.
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)
app.add_middleware(
    SecurityHeadersMiddleware,
    app_env=settings.app_env,
    csp=settings.content_security_policy,
)

# Consistent JSON error envelope for every failure path.
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

# Routers.
app.include_router(analytics.router)
app.include_router(assessment.router)
app.include_router(auth.router)
app.include_router(contentgen.router)
app.include_router(conversation.router)
app.include_router(curriculum.router)
app.include_router(diagnostic.router)
app.include_router(health.router)
app.include_router(motivation.router)
app.include_router(push.router)
app.include_router(srs.router)
app.include_router(survey.router)
app.include_router(ws.router)


@app.get("/healthz")
async def healthz() -> dict:
    """Service + provider status.

    Reports which voice provider class each factory actually returned. The
    factory falls back to Stub when creds are missing, so
    ``stt_active: "StubSTT"`` while ``stt_provider: "deepgram"`` is set
    immediately surfaces a misconfiguration.
    """
    from app.deps import get_pronunciation, get_stt, get_tts
    return {
        "status": "ok",
        "app_env": settings.app_env,
        "anthropic_key_set": bool(settings.anthropic_api_key),
        "stt_provider": settings.stt_provider,
        "stt_active": type(get_stt()).__name__,
        "tts_provider": settings.tts_provider,
        "tts_active": type(get_tts()).__name__,
        "pronunciation_provider": settings.pronunciation_provider,
        "pronunciation_active": type(get_pronunciation()).__name__,
    }
