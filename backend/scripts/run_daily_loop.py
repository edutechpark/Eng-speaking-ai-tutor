"""Foreground daily-task scheduler — wraps the cron sidecar's job inline.

Replaces a full cron daemon: a single Python process that sleeps until the
next scheduled UTC hour:minute and runs the supplied module. Robust enough
for one task per day, simpler to operate than installing crond into a slim
base image.

Usage (compose):
    command: ["python", "-m", "scripts.run_daily_loop", "--hour", "23",
              "--minute", "0", "--module", "scripts.push_daily"]
"""
from __future__ import annotations

import argparse
import asyncio
import importlib
import logging
from datetime import datetime, timedelta, timezone

log = logging.getLogger("scheduler.daily")


def _seconds_until(now: datetime, hour: int, minute: int) -> float:
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def _run_module(name: str) -> int:
    mod = importlib.import_module(name)
    fn = getattr(mod, "main", None)
    if fn is None:
        log.error("scheduler.module_has_no_main", extra={"data": {"module": name}})
        return 1
    out = fn()
    if asyncio.iscoroutine(out):
        out = asyncio.run(out)
    return int(out or 0)


def main() -> int:
    parser = argparse.ArgumentParser(prog="run_daily_loop")
    parser.add_argument("--hour", type=int, required=True,
                        help="UTC hour (0..23) to run at")
    parser.add_argument("--minute", type=int, default=0)
    parser.add_argument("--module", required=True,
                        help="Module with a main() entrypoint (e.g. scripts.push_daily)")
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()

    logging.basicConfig(
        level=args.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    log.info("scheduler.started", extra={"data": {
        "module": args.module, "hour_utc": args.hour, "minute_utc": args.minute,
    }})
    while True:
        now = datetime.now(timezone.utc)
        sleep_for = _seconds_until(now, args.hour, args.minute)
        log.info("scheduler.sleeping", extra={"data": {"seconds": int(sleep_for)}})
        # Sleep in chunks so signals (SIGTERM from compose stop) deliver promptly.
        end = now + timedelta(seconds=sleep_for)
        while datetime.now(timezone.utc) < end:
            import time
            time.sleep(min(60, (end - datetime.now(timezone.utc)).total_seconds()))
        try:
            rc = _run_module(args.module)
            log.info("scheduler.ran",
                     extra={"data": {"module": args.module, "rc": rc}})
        except Exception as e:                              # pragma: no cover
            log.exception("scheduler.failed",
                          extra={"data": {"module": args.module, "err": str(e)}})


if __name__ == "__main__":
    raise SystemExit(main())
