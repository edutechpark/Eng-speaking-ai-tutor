"""Eval runner — dispatches each case to its agent's adapter.

Adapters know HOW to:
  * Construct the agent with the supplied LLM client.
  * Convert the case's free-form ``input`` dict into the agent's typed input.
  * Call the agent and return the result as a plain dict (for assertions).

Replay mode wraps the LLM with a ``_ReplayLLM`` that always returns the
case's ``golden_llm_output`` — so the agent code (parsing/gating/fallback)
runs end-to-end without an API.

Live mode uses the caller-provided LLMClient; the adapter additionally
captures the raw text the agent saw so the runner can save it as the next
golden (workflow: capture once, replay forever, re-capture on model bump).
"""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Callable, Dict, List, Optional

from app.eval.assertions import evaluate
from app.eval.schema import (
    AssertionResult, CaseResult, EvalCase, EvalReport, Mode,
)
from app.llm.client import CacheBlock, LLMResponse, Message
from app.llm.models import Tier


# ── Replay LLM (deterministic stand-in) ────────────────────────────────
class _ReplayLLM:
    """Returns the same text on every ``complete`` call. Records calls so
    case adapters can also surface tier/temperature for tier-routing checks."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls: List[dict] = []

    async def complete(self, *, tier: Tier, system: List[CacheBlock],
                       messages: List[Message],
                       max_tokens: int = 512, temperature: float = 0.6) -> LLMResponse:
        self.calls.append({"tier": tier, "temperature": temperature})
        return LLMResponse(text=self.text, model="replay")

    async def complete_stream(self, *, tier, system, messages,
                              max_tokens=160, temperature=0.7) -> AsyncIterator[str]:
        # Streaming agents aren't in the eval suite yet; if they are, yield
        # the whole text as one chunk so parsers still see it.
        self.calls.append({"tier": tier, "temperature": temperature,
                           "streaming": True})
        yield self.text


# ── Capturing live wrapper (records last raw text per call) ────────────
class _CapturingLLM:
    def __init__(self, inner) -> None:
        self.inner = inner
        self.last_text: Optional[str] = None
        self.calls: List[dict] = []

    async def complete(self, **kwargs) -> LLMResponse:
        resp = await self.inner.complete(**kwargs)
        self.last_text = resp.text
        self.calls.append({"tier": kwargs.get("tier"),
                           "temperature": kwargs.get("temperature")})
        return resp


# ── Adapter contract ──────────────────────────────────────────────────
# adapter(case, llm) -> output_dict
Adapter = Callable[[EvalCase, Any], "asyncio.Future"]


class EvalRunner:
    def __init__(self, adapters: Dict[str, Adapter]) -> None:
        self._adapters = adapters

    async def run_case(self, case: EvalCase, *, mode: Mode,
                       live_llm: Optional[Any] = None) -> CaseResult:
        adapter = self._adapters.get(case.agent)
        if adapter is None:
            return CaseResult(case.id, case.agent, mode, False,
                              error=f"no adapter registered for agent '{case.agent}'")

        if mode == Mode.REPLAY:
            if case.golden_llm_output is None:
                return CaseResult(case.id, case.agent, mode, False,
                                  error="replay mode requires golden_llm_output")
            llm = _ReplayLLM(case.golden_llm_output)
        else:  # LIVE
            if live_llm is None:
                return CaseResult(case.id, case.agent, mode, False,
                                  error="live mode requires an LLM client")
            llm = _CapturingLLM(live_llm)

        try:
            output = await adapter(case, llm)
        except Exception as e:
            return CaseResult(case.id, case.agent, mode, False, error=f"adapter raised: {e}")

        results: List[AssertionResult] = [
            evaluate(a, output) for a in case.assertions
        ]
        passed = all(r.passed for r in results)
        return CaseResult(case.id, case.agent, mode, passed, results)

    async def run(self, cases: List[EvalCase], *, mode: Mode,
                  live_llm: Optional[Any] = None) -> EvalReport:
        rs = await asyncio.gather(*(
            self.run_case(c, mode=mode, live_llm=live_llm) for c in cases
        ))
        return EvalReport(mode=mode, cases=list(rs))
