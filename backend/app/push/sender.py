"""VAPID-signed Web Push sender.

``pywebpush`` is the de-facto Python implementation of RFC 8030 + VAPID
(RFC 8292). It's imported lazily so this module stays importable without
the SDK (matches ``ClaudeClient`` / voice-provider patterns).

Cleanup contract: when the push service returns 404 or 410 the subscription
is dead (browser uninstalled the SW, user revoked, etc.). The sender returns
``SendOutcome.GONE`` and the API layer removes the row from the store —
otherwise we'd dispatch to a dead endpoint every day.
"""
from __future__ import annotations

import enum
import json
import logging
from dataclasses import dataclass
from typing import Optional

from app.push.schema import PushSubscription
from app.voice.errors import ProviderNotConfigured

log = logging.getLogger("push.sender")


class SendOutcome(str, enum.Enum):
    SENT = "sent"               # 201/202 — accepted by the push service
    GONE = "gone"               # 404/410 — subscription dead; caller removes it
    FAILED = "failed"           # anything else; will retry next cycle


@dataclass
class SendResult:
    outcome: SendOutcome
    status: Optional[int] = None
    detail: str = ""


def classify_status(status: Optional[int]) -> SendOutcome:
    """Pure helper — pywebpush failure -> stable outcome bucket."""
    if status is None:
        return SendOutcome.FAILED
    if status in (200, 201, 202, 204):
        return SendOutcome.SENT
    if status in (404, 410):
        return SendOutcome.GONE
    return SendOutcome.FAILED


class VapidPushSender:
    """One sender per process — VAPID keys load once at construction."""

    def __init__(
        self,
        *,
        vapid_private_key: str,
        vapid_subject: str,
        ttl_seconds: int = 24 * 3600,
    ) -> None:
        if not vapid_private_key:
            raise ProviderNotConfigured("VAPID_PRIVATE_KEY is empty")
        if not vapid_subject or "@" not in vapid_subject:
            raise ProviderNotConfigured(
                "VAPID_SUBJECT must be a mailto: address or https URL"
            )
        self._private_key = vapid_private_key
        self._subject = vapid_subject
        self._ttl = ttl_seconds

    # ── Send ──────────────────────────────────────────────────────────
    def send(self, subscription: PushSubscription, payload: dict) -> SendResult:
        """Synchronous send — callers run it in a thread when async needed.

        Returns SendResult; never raises for transport errors so the daily
        scheduler can iterate the full subscription list without aborting.
        """
        try:
            from pywebpush import WebPushException, webpush  # lazy
        except ImportError as e:                            # pragma: no cover
            raise ProviderNotConfigured(
                "pywebpush not installed; `pip install -e .[push]`"
            ) from e
        try:
            webpush(
                subscription_info=subscription.to_webpush_info(),
                data=json.dumps(payload, ensure_ascii=False),
                vapid_private_key=self._private_key,
                vapid_claims={"sub": self._subject},
                ttl=self._ttl,
            )
            return SendResult(SendOutcome.SENT, status=201)
        except WebPushException as e:                       # pragma: no cover
            status = getattr(getattr(e, "response", None), "status_code", None)
            outcome = classify_status(status)
            log.info("push.send_failed", extra={"data": {
                "endpoint": subscription.endpoint, "status": status,
                "outcome": outcome.value,
            }})
            return SendResult(outcome, status=status, detail=str(e))
        except Exception as e:                              # pragma: no cover
            log.warning("push.send_error", extra={"data": {"err": str(e)}})
            return SendResult(SendOutcome.FAILED, detail=str(e))


def make_sender(*, vapid_private_key: str, vapid_subject: str) -> Optional[VapidPushSender]:
    """Factory — returns None when VAPID isn't configured (push silently
    disabled, matches the voice-provider stub-fallback ergonomics)."""
    if not vapid_private_key or not vapid_subject:
        return None
    try:
        return VapidPushSender(
            vapid_private_key=vapid_private_key, vapid_subject=vapid_subject,
        )
    except ProviderNotConfigured as e:
        log.warning("push.disabled", extra={"data": {"err": str(e)}})
        return None
