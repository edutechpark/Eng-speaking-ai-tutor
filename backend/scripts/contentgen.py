"""Offline CLI for Agent 9 (Content Generator).

Usage (from backend/):
  # Generate a batch and write it to app/content/generated/ (approved=false).
  python -m scripts.contentgen generate --domain 4 --cefr A2 --count 3

  # List batches with their approval status.
  python -m scripts.contentgen list

  # Approve a batch (flips approved=true; registry auto-loads on next start).
  python -m scripts.contentgen approve <filename>

Approved batches feed the runtime registry through ``generated_loader``; no
code change needed to make them appear in the scenario picker.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

# Make ``app`` importable when run as a module from backend/.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents.content_generator import ContentGenerator       # noqa: E402
from app.contentgen.schema import ContentRequest                # noqa: E402
from app.deps import get_llm                                    # noqa: E402

GENERATED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "app", "content", "generated",
)


def _filename(req: ContentRequest, ts: datetime) -> str:
    stamp = ts.strftime("%Y%m%dT%H%M%S")
    return f"d{req.domain}_{req.cefr_target.lower()}_{stamp}.json"


async def _cmd_generate(args: argparse.Namespace) -> int:
    req = ContentRequest(
        domain=args.domain, cefr_target=args.cefr.upper(),
        count=args.count, can_do_hint=args.hint or "",
    )
    batch = await ContentGenerator(get_llm()).generate(req)
    os.makedirs(GENERATED_DIR, exist_ok=True)
    path = os.path.join(GENERATED_DIR, _filename(req, datetime.now(timezone.utc)))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(batch.to_json_dict(), f, ensure_ascii=False, indent=2)
    print(f"✅ wrote {len(batch.scenarios)} scenario(s) -> {path}")
    print("   approved=false — review the JSON, then run:")
    print(f"     python -m scripts.contentgen approve {os.path.basename(path)}")
    return 0


def _cmd_list(_: argparse.Namespace) -> int:
    if not os.path.isdir(GENERATED_DIR):
        print("(no generated batches yet)")
        return 0
    files = [f for f in sorted(os.listdir(GENERATED_DIR)) if f.endswith(".json")]
    if not files:
        print("(no generated batches yet)")
        return 0
    for name in files:
        path = os.path.join(GENERATED_DIR, name)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"  ⚠️  {name}  (load failed: {e})")
            continue
        flag = "✅ approved" if data.get("approved") else "🕓 pending"
        n = len(data.get("scenarios", []))
        print(f"  {flag}  {name}  ({n} scenarios)")
    return 0


def _cmd_approve(args: argparse.Namespace) -> int:
    path = os.path.join(GENERATED_DIR, args.filename)
    if not os.path.isfile(path):
        print(f"❌ not found: {path}", file=sys.stderr)
        return 1
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if data.get("approved"):
        print(f"(already approved) {args.filename}")
        return 0
    data["approved"] = True
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    n = len(data.get("scenarios", []))
    print(f"✅ approved {n} scenario(s) in {args.filename} — registry will load on next start.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="contentgen")
    sub = parser.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="Generate a new scenario batch via Opus.")
    g.add_argument("--domain", type=int, required=True, choices=[1, 2, 3, 4, 5])
    g.add_argument("--cefr", required=True, choices=["A1", "A2", "B1", "B2", "C1", "C2"])
    g.add_argument("--count", type=int, default=2)
    g.add_argument("--hint", default=None, help="Optional Can-Do anchor.")
    g.set_defaults(func=lambda a: asyncio.run(_cmd_generate(a)))

    sub.add_parser("list", help="List generated batches with approval status.") \
        .set_defaults(func=_cmd_list)

    a = sub.add_parser("approve", help="Mark a batch approved so the registry loads it.")
    a.add_argument("filename")
    a.set_defaults(func=_cmd_approve)

    args = parser.parse_args()
    return args.func(args) or 0


if __name__ == "__main__":
    raise SystemExit(main())
