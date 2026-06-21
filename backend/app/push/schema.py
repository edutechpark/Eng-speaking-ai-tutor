"""Web Push subscription model.

A learner can have multiple subscriptions (one per device/browser), keyed by
the subscription endpoint URL the browser hands us. We dedupe on endpoint so
re-subscribing from the same browser updates rather than duplicates.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PushSubscription:
    """Mirrors the W3C ``PushSubscription`` shape the browser produces.

    Fields are flat strings so storage / transport / pywebpush all accept the
    same instance with no conversion.
    """
    learner_id: str
    endpoint: str      # unique per browser/device — the dedupe key
    p256dh: str        # base64url client public key
    auth: str          # base64url auth secret
    user_agent: str = ""

    def to_webpush_info(self) -> dict:
        """Shape pywebpush expects in ``subscription_info``."""
        return {"endpoint": self.endpoint,
                "keys": {"p256dh": self.p256dh, "auth": self.auth}}
