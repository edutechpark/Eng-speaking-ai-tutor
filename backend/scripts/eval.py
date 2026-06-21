"""Offline CLI for the LLM eval suite.

Usage (from backend/):
  python -m scripts.eval list                            # show all cases
  python -m scripts.eval run                             # replay everything
  python -m scripts.eval run --agent diagnostic          # subset by agent
  python -m scripts.eval run --tag regression            # subset by tag
  python -m scripts.eval run --live                      # call real LLM (needs ANTHROPIC_API_KEY)

Exit code = number of failing cases (0 on success).
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.eval.adapters import ADAPTERS                              # noqa: E402
from app.eval.golden import ALL_CASES             # noqa: E402
from app.eval.runner import EvalRunner                              # noqa: E402
from app.eval.schema import EvalReport, Mode                        # noqa: E402


def _select(args: argparse.Namespace):
    cases = list(ALL_CASES)
    if args.agent:
        cases = [c for c in cases if c.agent == args.agent]
    if args.tag:
        cases = [c for c in cases if args.tag in c.tags]
    return cases


def _cmd_list(args: argparse.Namespace) -> int:
    cases = _select(args)
    by: dict = {}
    for c in cases:
        by.setdefault(c.agent, []).append(c)
    if not cases:
        print("(no matching cases)")
        return 0
    for agent in sorted(by):
        print(f"\n# {agent}  ({len(by[agent])} cases)")
        for c in by[agent]:
            tags = " ".join(f"[{t}]" for t in c.tags)
            print(f"  {c.id:40s}  {tags}  — {c.description}")
    return 0


def _print_report(report: EvalReport) -> None:
    for cr in report.cases:
        mark = "✅" if cr.passed else "❌"
        print(f"{mark} {cr.agent:18s} {cr.case_id:42s} "
              f"{cr.n_passed}/{cr.n_total} assertions"
              + (f"  ({cr.error})" if cr.error else ""))
        if not cr.passed:
            for ar in cr.assertions:
                if not ar.passed:
                    print(f"     · {ar.assertion.kind} {ar.assertion.path}: {ar.detail}")
    print(f"\n{report.n_cases_passed}/{report.n_cases_total} cases passed")


def _cmd_run(args: argparse.Namespace) -> int:
    cases = _select(args)
    if not cases:
        print("(no matching cases)")
        return 0
    runner = EvalRunner(ADAPTERS)
    live_llm = None
    mode = Mode.REPLAY
    if args.live:
        from app.deps import get_llm
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("⚠️  --live requires ANTHROPIC_API_KEY; falling back to replay mode.")
        else:
            mode = Mode.LIVE
            live_llm = get_llm()
    report = asyncio.run(runner.run(cases, mode=mode, live_llm=live_llm))
    print(f"\nMode: {mode.value}")
    _print_report(report)
    n_failed = report.n_cases_total - report.n_cases_passed
    return n_failed


def main() -> int:
    parser = argparse.ArgumentParser(prog="eval")
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name, help_ in (("list", "List eval cases."),
                        ("run", "Run eval cases.")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--agent", help="filter by agent name")
        p.add_argument("--tag", help="filter by tag (smoke/regression/edge)")
        if name == "run":
            p.add_argument("--live", action="store_true",
                           help="call real LLM (needs ANTHROPIC_API_KEY)")

    args = parser.parse_args()
    if args.cmd == "list":
        return _cmd_list(args)
    return _cmd_run(args)


if __name__ == "__main__":
    raise SystemExit(main())
