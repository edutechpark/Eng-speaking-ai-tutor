"""Pure helpers for the JSON error envelope.

Kept FastAPI-free so the helpers can be unit-tested with stdlib only. The
actual FastAPI exception handlers live in ``error_handlers.py``.
"""
from __future__ import annotations

from typing import Any, Dict

from app.logging_conf import get_trace_id


def error_envelope(*, error: str, detail: str, trace_id: str = "") -> Dict[str, Any]:
    """Canonical error shape returned by every failure path."""
    return {"error": error, "detail": detail, "trace_id": trace_id or get_trace_id()}


_STATUS_SLUGS = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "rate_limited",
    500: "internal_error",
    502: "bad_gateway",
    503: "service_unavailable",
    504: "gateway_timeout",
}


def _slug_for_status(status_code: int) -> str:
    return _STATUS_SLUGS.get(status_code, f"http_{status_code}")
