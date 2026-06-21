"""Golden case registry — all eval cases across all agents.

Cases stay in code (not JSON) so the assertions can use Python predicates
and so the language server catches typos at import time. Each agent's cases
live in their own module to keep diffs reviewable.
"""
from __future__ import annotations

from typing import List

from app.eval.golden import (
    assessment_cases, curriculum_cases, diagnostic_cases, error_correction_cases,
)
from app.eval.schema import EvalCase


ALL_CASES: List[EvalCase] = [
    *diagnostic_cases.CASES,
    *curriculum_cases.CASES,
    *assessment_cases.CASES,
    *error_correction_cases.CASES,
]


def by_agent(name: str) -> List[EvalCase]:
    return [c for c in ALL_CASES if c.agent == name]


def by_tag(tag: str) -> List[EvalCase]:
    return [c for c in ALL_CASES if tag in c.tags]
