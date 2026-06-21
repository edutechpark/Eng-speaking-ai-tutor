"""Helpers for coaxing and parsing JSON structured output from LLM text.

Production Claude calls should prefer tool_use / forced JSON, but parsing is
kept robust here so the same code path works with either approach and with the
fake client in tests. ``extract_json`` tolerates ```json fences and leading
prose.
"""
from __future__ import annotations

import json
from typing import Any, Optional


def extract_json(text: str) -> Optional[Any]:
    """Return the first JSON value embedded in ``text``, or None."""
    if not text:
        return None
    s = text.strip()

    # Strip a ```json ... ``` (or bare ```) fence if present.
    if s.startswith("```"):
        s = s.split("```", 2)[1] if s.count("```") >= 2 else s.strip("`")
        if s.lstrip().startswith("json"):
            s = s.lstrip()[4:]
        s = s.strip()

    # Fast path: the whole thing is JSON.
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass

    # Fallback: scan for the first balanced {...} or [...] block.
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = s.find(open_ch)
        if start == -1:
            continue
        depth = 0
        for i in range(start, len(s)):
            if s[i] == open_ch:
                depth += 1
            elif s[i] == close_ch:
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(s[start : i + 1])
                    except json.JSONDecodeError:
                        break
    return None
