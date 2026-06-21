"""Cohort-level metrics CLI — DEVELOPMENT_PLAN §10 KPIs for beta validation.

  python -m scripts.metrics              # pretty-printed human-readable
  python -m scripts.metrics --json       # newline-delimited JSON for piping

Reads from whatever STORAGE_BACKEND the running service is configured for,
so it works against in-memory dev data AND production Postgres without
config changes. Safe to run on a live service — read-only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.analytics.cohort import build_snapshot                       # noqa: E402
from app.deps import get_analytics_store, get_mastery_store           # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(prog="metrics")
    parser.add_argument("--json", action="store_true",
                        help="Emit JSON (one object) instead of pretty text.")
    args = parser.parse_args()

    snap = build_snapshot(
        events=get_analytics_store().iter_all(),
        records=get_mastery_store().iter_all(),
        now=datetime.now(timezone.utc),
    )

    if args.json:
        print(json.dumps(snap.to_dict(), ensure_ascii=False))
        return 0

    d = snap.to_dict()
    print(f"📊 cohort snapshot — {d['generated_at_iso']}\n")
    print("Active learners")
    print(f"  1d  : {d['active_learners']['1d']}")
    print(f"  7d  : {d['active_learners']['7d']}")
    print(f"  30d : {d['active_learners']['30d']}\n")

    print("Engagement")
    print(f"  est. minutes / active day (7d) : {d['minutes_per_active_day_7d']}\n")

    print("Retention (cohort-based)")
    for k in ("d1", "d7", "d30"):
        r = d["retention"][k]
        pct = f"{r['rate'] * 100:.1f}%" if r["cohort"] else "—"
        print(f"  {k.upper():>3s}: {r['returned']}/{r['cohort']} ({pct})")
    print()

    print("Domain mastery rate")
    for dom, rate in sorted(d["domain_mastery_rate"].items()):
        print(f"  domain {dom}: {rate * 100:.1f}%")
    print()

    print("Self-reported confidence (1–5)")
    for window in ("7d", "30d"):
        c = d[f"confidence_{window}"]
        mean = f"{c['mean']:.2f}" if c["n"] else "—"
        print(f"  {window:>3s}: mean={mean}  n={c['n']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
