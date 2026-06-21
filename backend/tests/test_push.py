"""Stdlib-only verification of Agent 8's last mile — Web Push delivery.

We can't actually contact a push service in CI, so this suite covers the
boundary we own:
  - Subscription shape / pywebpush adapter mapping.
  - In-memory store: per-learner isolation, upsert dedup on endpoint,
    explicit remove.
  - VAPID sender: classify_status outcome buckets, construction guards
    (empty key / bad subject), factory disables when keys absent.
  - The daily dispatcher's "GONE -> remove from store" loop pattern.

The actual transport is exercised manually + via the cron job in production;
its only failure modes (network / push-service quirks) aren't worth a fake.
"""
from __future__ import annotations

import unittest

from app.push.schema import PushSubscription
from app.push.sender import SendOutcome, classify_status, make_sender
from app.push.store import InMemoryPushStore
from app.voice.errors import ProviderNotConfigured


# ── Subscription / pywebpush mapping ──────────────────────────────────
class SubscriptionShapeTest(unittest.TestCase):
    def test_to_webpush_info_matches_sdk_expected_shape(self):
        sub = PushSubscription(
            learner_id="u1", endpoint="https://push.example/abc",
            p256dh="P", auth="A", user_agent="UA",
        )
        info = sub.to_webpush_info()
        self.assertEqual(info, {
            "endpoint": "https://push.example/abc",
            "keys": {"p256dh": "P", "auth": "A"},
        })


# ── Store basics ──────────────────────────────────────────────────────
def _sub(learner="u1", endpoint="https://push.example/a"):
    return PushSubscription(learner, endpoint, "p", "a", "ua")


class StoreTest(unittest.TestCase):
    def test_per_learner_isolation(self):
        store = InMemoryPushStore()
        store.upsert(_sub("u1", "e1"))
        store.upsert(_sub("u2", "e2"))
        self.assertEqual(len(store.list_for("u1")), 1)
        self.assertEqual(len(store.list_for("u2")), 1)
        self.assertEqual(len(store.list_for("nobody")), 0)
        self.assertEqual(len(store.all_subscriptions()), 2)

    def test_upsert_dedups_on_endpoint(self):
        store = InMemoryPushStore()
        store.upsert(_sub("u1", "e1"))
        store.upsert(_sub("u1", "e1"))   # same endpoint -> replace
        store.upsert(_sub("u1", "e2"))   # different endpoint -> add
        self.assertEqual(len(store.list_for("u1")), 2)

    def test_remove_returns_true_when_present_else_false(self):
        store = InMemoryPushStore()
        store.upsert(_sub("u1", "e1"))
        self.assertTrue(store.remove("u1", "e1"))
        self.assertFalse(store.remove("u1", "e1"))    # already gone
        self.assertFalse(store.remove("u2", "anything"))


# ── classify_status (pure outcome bucketing) ──────────────────────────
class ClassifyStatusTest(unittest.TestCase):
    def test_2xx_is_sent(self):
        for code in (200, 201, 202, 204):
            self.assertEqual(classify_status(code), SendOutcome.SENT, code)

    def test_404_and_410_are_gone(self):
        # 410 Gone is the canonical "subscription dead, stop sending" signal.
        self.assertEqual(classify_status(404), SendOutcome.GONE)
        self.assertEqual(classify_status(410), SendOutcome.GONE)

    def test_other_codes_are_failed_retryable(self):
        for code in (None, 400, 401, 429, 500, 502, 504):
            self.assertEqual(classify_status(code), SendOutcome.FAILED, code)


# ── Sender construction guards ────────────────────────────────────────
class SenderConstructionTest(unittest.TestCase):
    def test_empty_private_key_raises(self):
        from app.push.sender import VapidPushSender
        with self.assertRaises(ProviderNotConfigured):
            VapidPushSender(vapid_private_key="", vapid_subject="mailto:x@y.z")

    def test_subject_must_be_mailto_or_url(self):
        from app.push.sender import VapidPushSender
        with self.assertRaises(ProviderNotConfigured):
            VapidPushSender(vapid_private_key="k", vapid_subject="not-a-subject")

    def test_make_sender_returns_none_when_disabled(self):
        # Either key missing -> push is disabled, factory returns None.
        self.assertIsNone(make_sender(vapid_private_key="",
                                      vapid_subject="mailto:x@y.z"))
        self.assertIsNone(make_sender(vapid_private_key="k",
                                      vapid_subject=""))

    def test_make_sender_returns_instance_when_configured(self):
        sender = make_sender(vapid_private_key="k",
                             vapid_subject="mailto:x@y.z")
        self.assertIsNotNone(sender)


# ── "GONE -> remove from store" loop (the daily dispatcher's contract) ─
class GoneCleanupContractTest(unittest.TestCase):
    """The daily dispatcher relies on this exact loop pattern: send each
    subscription, and when the sender reports GONE, remove that row from
    the store so we never hit a dead endpoint again."""

    def test_gone_subscriptions_get_removed(self):
        store = InMemoryPushStore()
        store.upsert(_sub("u1", "alive"))
        store.upsert(_sub("u1", "dead-1"))
        store.upsert(_sub("u1", "dead-2"))

        # Simulate what the dispatcher would see from the sender.
        for sub in store.list_for("u1"):
            simulated_status = 410 if sub.endpoint.startswith("dead") else 201
            outcome = classify_status(simulated_status)
            if outcome == SendOutcome.GONE:
                store.remove(sub.learner_id, sub.endpoint)

        remaining = store.list_for("u1")
        self.assertEqual([s.endpoint for s in remaining], ["alive"])


if __name__ == "__main__":
    unittest.main()
