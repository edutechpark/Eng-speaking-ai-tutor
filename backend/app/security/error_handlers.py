"""FastAPI exception handlers using the pure helpers in ``errors.py``.

Imported only from ``main.py``; not pulled in by tests, so the FastAPI
dependency stays out of the stdlib-only test graph.
"""
from __future__ import annotations

import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.security.errors import _slug_for_status, error_envelope

log = logging.getLogger("security.errors")


async def http_exception_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _slug_for_status(exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_envelope(error=code, detail=str(exc.detail)),
    )


async def validation_exception_handler(
    _: Request, exc: RequestValidationError,
) -> JSONResponse:
    log.info("validation_failed", extra={"data": {"errors": exc.errors()}})
    msg = "; ".join(
        f"{'.'.join(str(p) for p in e.get('loc', []))}: {e.get('msg', '')}".strip(": ")
        for e in exc.errors()
    ) or "invalid request"
    return JSONResponse(
        status_code=422,
        content=error_envelope(error="validation_error", detail=msg),
    )


async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    log.warning("unhandled_exception", extra={"data": {"type": type(exc).__name__,
                                                       "err": str(exc)}})
    return JSONResponse(
        status_code=500,
        content=error_envelope(error="internal_error",
                               detail="An unexpected error occurred."),
    )
