"""Daily Web Push reminder dispatcher.

Iterates every subscription, asks Agent 8 (Motivation) what to say to that
learner today, and sends one push per subscription. Dead subscriptions
(HTTP 404/410) are removed from the store so we don't keep dispatching to
uninstalled browsers.

Cron-friendly: exits 0 on success, nonzero on configuration errors. Idempotent
within a day if you re-run (the same MotivationCard will be derived from the
same activity state).

Example crontab entry (UTC 23:00 → KST 08:00 next morning):
    0 23 * * * cd /srv/tutor/backend && python -m scripts.push_daily

Usage:
    python -m scripts.push_daily            # send to every subscription
    python -m scripts.push_daily --dry-run  # log what would be sent, send nothing
    python -m scripts.push_daily --learner anon  # send only this learner
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.affective.signals import ActivitySignals                       # noqa: E402
from app.agents.motivation import Motivation                            # noqa: E402
from app.analytics.aggregator import (                                  # noqa: E402
    avg_score_last_n_days, sessions_last_n_days, streak_days,
)
from app.deps import (                                                  # noqa: E402
    get_analytics_store, get_llm, get_push_sender, get_push_store, get_srs_agent,
)
from app.logging_conf import configure_logging                          # noqa: E402
from app.push.sender import SendOutcome                                 # noqa: E402

log = logging.getLogger("push.daily")


def _days_since_last(events, now: datetime) -> int:
    if not events:
        return 9999
    return max(0, (now - max(e.ts for e in events)).days)


async def _card_for(learner_id: str):
    """Build today's MotivationCard the same way the API does."""
    now = datetime.now(timezone.utc)
    events = get_analytics_store().list(learner_id)
    signals = ActivitySignals(
        streak_days=streak_days(events, now=now),
        sessions_last_7d=sessions_last_n_days(events, 7, now=now),
        avg_score_last_7d=avg_score_last_n_days(events, 7, now=now),
        srs_due_today=get_srs_agent().count_due(learner_id, now=now),
        days_since_last_activity=_days_since_last(events, now),
    )
    return await Motivation(get_llm()).today(signals)


async def run(args: argparse.Namespace) -> int:
    sender = get_push_sender()
    if sender is None:
        log.warning("push.daily.disabled — VAPID keys not configured; nothing to do.")
        return 0

    store = get_push_store()
    subs = store.all_subscriptions()
    if args.learner:
        subs = [s for s in subs if s.learner_id == args.learner]
    if not subs:
        log.info("push.daily.empty", extra={"data": {"learner": args.learner}})
        return 0

    sent = gone = failed = 0
    # Cache cards per-learner so multiple devices share one Motivation call.
    cards: dict = {}
    for sub in subs:
        if sub.learner_id not in cards:
            cards[sub.learner_id] = await _card_for(sub.learner_id)
        card = cards[sub.learner_id]
        payload = {
            "title": "오늘의 영어",
            "body": card.push_copy,
            "url": "/",          # Service Worker opens this on notification click
        }
        if args.dry_run:
            log.info("push.daily.dry_run", extra={"data": {
                "learner": sub.learner_id, "endpoint_host": _host(sub.endpoint),
                "body": card.push_copy,
            }})
            sent += 1
            continue

        result = await asyncio.to_thread(sender.send, sub, payload)
        if result.outcome == SendOutcome.SENT:
            sent += 1
        elif result.outcome == SendOutcome.GONE:
            # Push service told us the subscription is dead — clean up so the
            # store doesn't grow forever and we don't keep retrying.
            store.remove(sub.learner_id, sub.endpoint)
            gone += 1
        else:
            failed += 1
            log.info("push.daily.retry_next_cycle",
                     extra={"data": {"learner": sub.learner_id,
                                     "status": result.status,
                                     "detail": result.detail}})
    print(f"sent={sent} gone={gone} failed={failed}")
    return 0


def _host(url: str) -> str:
    """Pull just the host so logs don't carry the full endpoint URL (PII-ish)."""
    try:
        from urllib.parse import urlparse
        return urlparse(url).netloc
    except Exception:
        return "?"


def main() -> int:
    parser = argparse.ArgumentParser(prog="push_daily",
                                     description="Send today's motivation push to every subscriber.")
    parser.add_argument("--learner", help="Only send for this learner_id")
    parser.add_argument("--dry-run", action="store_true",
                        help="Log what would be sent; do not actually send")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    configure_logging(args.log_level)
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
