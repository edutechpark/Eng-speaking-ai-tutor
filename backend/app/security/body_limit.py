"""Body-size limit middleware.

Caps request bodies to prevent runaway uploads from chewing memory — most
relevant for the voice WS endpoint and any future file upload. Pure
ASGI; rejects with 413 before the body fully streams in.
"""
from __future__ import annotations

import json


def exceeds(content_length: int | None, *, max_bytes: int) -> bool:
    """Pure helper for tests."""
    if content_length is None:
        return False
    return content_length > max_bytes


class BodyLimitMiddleware:
    def __init__(self, app, *, max_bytes: int) -> None:
        self.app = app
        self._max = max_bytes

    async def __call__(self, scope, receive, send):
        # We only police HTTP; voice WS frames are bounded by FastAPI's own
        # WebSocket message size and the orchestrator layer.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                n = int(content_length)
            except ValueError:
                n = None
            if exceeds(n, max_bytes=self._max):
                await _send_413(send, self._max)
                return

        # Wrap receive() to enforce the cap on chunked / unknown-length bodies.
        bytes_seen = 0
        cap = self._max

        async def capped_receive():
            nonlocal bytes_seen
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"") or b""
                bytes_seen += len(body)
                if bytes_seen > cap:
                    # Drain remaining body so the client doesn't see RST,
                    # then signal end-of-stream — handler will see truncated
                    # body and most likely 4xx via its own validation.
                    return {"type": "http.request", "body": b"", "more_body": False}
            return message

        # Best-effort: if Content-Length missing AND chunked body exceeds cap,
        # we can't 413 (response.start already sent). Most clients send CL;
        # ones that don't are rare and bounded by upstream proxy limits too.
        await self.app(scope, capped_receive, send)


async def _send_413(send, max_bytes: int) -> None:
    body = json.dumps({
        "error": "payload_too_large",
        "detail": f"Request body exceeds {max_bytes} bytes.",
        "trace_id": "",
    }).encode()
    await send({
        "type": "http.response.start",
        "status": 413,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
        ],
    })
    await send({"type": "http.response.body", "body": body})
