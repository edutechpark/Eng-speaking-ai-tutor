"""Eval framework data model.

This is a separate testing layer from ``tests/test_*.py``:

  unit tests — verify our PARSING / GATING / FALLBACK logic with a FakeLLM
               that returns predetermined text. They catch our bugs.

  eval cases — verify SEMANTIC PROPERTIES of agent outputs. In ``replay`` mode
               they exercise the agent against a captured LLM response (so
               they're deterministic + offline); in ``live`` mode they call
               the real LLM and grade the actual response. They catch model
               drift across upgrades (4.7 → 4.8 → 5.x).

When a model is upgraded, the workflow is:
  1. Re-run eval suite in ``live`` mode — see what changed.
  2. For improvements, re-capture goldens.
  3. For regressions, fix prompts/gates or pin the prior model.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


class Mode(str, enum.Enum):
    REPLAY = "replay"   # use captured ``golden_llm_output``, never call the API
    LIVE = "live"       # call the configured LLM client; capture for future replay


# ── Assertions ────────────────────────────────────────────────────────
@dataclass
class Assertion:
    """One semantic check against the agent's parsed output dict.

    ``path`` is a dotted path into the output (e.g. ``scores.task`` or
    ``cefr_overall``). ``kind`` selects which assertion implementation
    in ``app.eval.assertions`` runs.
    """
    kind: str                                  # in_set | present | length | equals | matches | predicate
    path: str = ""
    expected: Any = None
    op: str = ">="                             # for "length": >= | > | == | <= | <
    predicate: Optional[Callable[[Any], bool]] = None
    description: str = ""


# ── Case + result ─────────────────────────────────────────────────────
@dataclass
class EvalCase:
    id: str
    agent: str                                 # "diagnostic" | "curriculum" | "assessment" | ...
    description: str
    tags: List[str]
    # Free-form input the case-runner knows how to feed to its agent.
    input: Dict[str, Any]
    assertions: List[Assertion]
    # For replay mode: the LLM raw text that will be fed into the agent's
    # parser. For live mode: this is the AUTHORITATIVE record of the last
    # successful capture (used as default if no API key at run-time).
    golden_llm_output: Optional[str] = None


@dataclass
class AssertionResult:
    assertion: Assertion
    passed: bool
    actual: Any = None
    detail: str = ""


@dataclass
class CaseResult:
    case_id: str
    agent: str
    mode: Mode
    passed: bool
    assertions: List[AssertionResult] = field(default_factory=list)
    error: str = ""

    @property
    def n_passed(self) -> int:
        return sum(1 for a in self.assertions if a.passed)

    @property
    def n_total(self) -> int:
        return len(self.assertions)


@dataclass
class EvalReport:
    mode: Mode
    cases: List[CaseResult] = field(default_factory=list)

    @property
    def n_cases_passed(self) -> int:
        return sum(1 for c in self.cases if c.passed)

    @property
    def n_cases_total(self) -> int:
        return len(self.cases)

    @property
    def all_passed(self) -> bool:
        return all(c.passed for c in self.cases)
