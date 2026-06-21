"""Security headers middleware.

We separate the (pure) header computation from the (stateful) ASGI middleware
so the policy can be unit-tested without spinning up a server. Headers are
applied to every response from the FastAPI app — even error responses.

Permissions-Policy explicitly allows ``microphone=(self)`` because the voice
loop needs it; other surfaces are opt-out to limit attack surface.
"""
from __future__ import annotations

from typing import Dict


def build_security_headers(*, app_env: str, csp: str = "") -> Dict[str, str]:
    """Pure-function header builder. ``app_env`` controls HSTS (prod only)."""
    headers: Dict[str, str] = {
        # Block content-type sniffing — important for any user-uploaded media.
        "X-Content-Type-Options": "nosniff",
        # Disallow framing — protects against clickjacking.
        "X-Frame-Options": "DENY",
        # Limit referrer leakage cross-origin.
        "Referrer-Policy": "strict-origin-when-cross-origin",
        # Voice loop needs mic; everything else off by default. Keep narrow.
        "Permissions-Policy": (
            "microphone=(self), camera=(), geolocation=(), payment=(), "
            "usb=(), gyroscope=(), magnetometer=()"
        ),
        # Prevent legacy browsers' "open in xls" guessing for downloads.
        "X-Permitted-Cross-Domain-Policies": "none",
    }
    if csp:
        headers["Content-Security-Policy"] = csp
    if app_env == "prod":
        # 6 months HSTS, allow subdomains. Only safe when serving exclusively
        # over HTTPS — set APP_ENV=prod only behind TLS.
        headers["Strict-Transport-Security"] = "max-age=15552000; includeSubDomains"
    return headers


class SecurityHeadersMiddleware:
    """Pure ASGI middleware — attaches the computed header set to responses."""

    def __init__(self, app, *, app_env: str, csp: str = "") -> None:
        self.app = app
        self._headers = build_security_headers(app_env=app_env, csp=csp)
        self._encoded = [(k.lower().encode(), v.encode()) for k, v in self._headers.items()]

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                existing = list(message.get("headers", []))
                # Don't clobber upstream headers if they're already set.
                existing_keys = {k.lower() for k, _ in existing}
                for k, v in self._encoded:
                    if k not in existing_keys:
                        existing.append((k, v))
                message["headers"] = existing
            await send(message)

        await self.app(scope, receive, send_with_headers)
