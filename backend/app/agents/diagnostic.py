"""Agent 2 — Diagnostic / Placement.

Runs a 5-probe placement test (A1→B1) and produces a CEFREstimate scoring the
learner on 4 skill axes (vocab / grammar / fluency / pronunciation). Uses the
DEEP tier (Opus 4.7) for the final estimation — this is a one-time, accuracy-
critical call, not a latency-sensitive turn (AGENTS.md §Agent 2).

State is held by the caller (the API layer or a future placement session
record); the agent itself is stateless and easy to test.

Adaptive early-exit: if the learner answers the first 3 probes confidently and
hits B1 markers, we can skip the rest (efficient placement). Phase 0 keeps
this simple — always runs all 5 — and exposes a hook for adaptivity later.
"""
from __future__ import annotations

import logging
from typing import List, Optional

from app.diagnostic.probes import PROBES, PROBES_BY_ID
from app.diagnostic.schema import CEFREstimate, Probe, ProbeResponse, CEFR_LEVELS, SKILL_AXES
from app.llm.client import CacheBlock, LLMClient, Message
from app.llm.json_utils import extract_json
from app.llm.models import Tier

log = logging.getLogger("agent.diagnostic")

_SYSTEM = """You are a CEFR placement examiner for adult Korean learners of English.

You will receive a JSON array of probe/response pairs. Estimate the learner's
proficiency conservatively using CEFR descriptors. Do not over-credit a single
strong reply.

Return STRICT JSON only:
{{
  "cefr_overall": "A1|A2|B1|B2|C1|C2",
  "skills": {{
    "vocab": "A1|...|C2",
    "grammar": "A1|...|C2",
    "fluency": "A1|...|C2",
    "pronunciation": "A1|...|C2"
  }},
  "strengths": ["<short Korean>", ...],
  "weaknesses": ["<short Korean>", ...],
  "rationale_ko": "<2-3문장 한국어 근거>"
}}

Rules:
- Cite ACTUAL response features (verb forms, vocabulary range, hesitations).
- pronunciation: estimate from spelling/grammar patterns if no audio score is
  given; lean conservative.
- If responses are mostly silent or unintelligible, return A1 with a note."""


class Diagnostic:
    def __init__(self, llm: LLMClient, probes: Optional[List[Probe]] = None) -> None:
        self._llm = llm
        self._probes = probes or PROBES

    # ── Placement progression ──────────────────────────────────────────
    def first_probe(self) -> Probe:
        return self._probes[0]

    def next_probe(self, completed_ids: List[str]) -> Optional[Probe]:
        """Return the next unanswered probe, or None when placement is done."""
        for p in self._probes:
            if p.id not in completed_ids:
                return p
        return None

    # ── Final estimation (DEEP tier) ───────────────────────────────────
    async def estimate(self, responses: List[ProbeResponse]) -> CEFREstimate:
        import json

        payload = [
            {
                "probe_id": r.probe_id,
                "probe_target": PROBES_BY_ID[r.probe_id].cefr_target
                    if r.probe_id in PROBES_BY_ID else "unknown",
                "probe_skill": PROBES_BY_ID[r.probe_id].skill
                    if r.probe_id in PROBES_BY_ID else "unknown",
                "prompt": PROBES_BY_ID[r.probe_id].prompt_en
                    if r.probe_id in PROBES_BY_ID else "",
                "response": r.text,
            }
            for r in responses
        ]
        resp = await self._llm.complete(
            tier=Tier.DEEP,                      # accuracy > latency for placement
            system=[CacheBlock(_SYSTEM, cache=True)],
            messages=[Message(role="user", content=json.dumps(payload, ensure_ascii=False))],
            max_tokens=600,
            temperature=0.1,                     # near-deterministic for grading
        )
        return self._parse(resp.text)

    def _parse(self, text: str) -> CEFREstimate:
        data = extract_json(text) or {}
        if not isinstance(data, dict):
            data = {}

        overall = _coerce_cefr(data.get("cefr_overall"), default="A1")
        skills_in = data.get("skills") or {}
        skills = {
            axis: _coerce_cefr((skills_in or {}).get(axis), default=overall)
            for axis in SKILL_AXES
        }
        strengths = [str(s) for s in (data.get("strengths") or []) if s]
        weaknesses = [str(s) for s in (data.get("weaknesses") or []) if s]
        rationale = str(data.get("rationale_ko") or "")
        return CEFREstimate(
            cefr_overall=overall,
            skills=skills,
            strengths=strengths,
            weaknesses=weaknesses,
            rationale_ko=rationale,
        )


def _coerce_cefr(value, default: str) -> str:
    if isinstance(value, str) and value.upper() in CEFR_LEVELS:
        return value.upper()
    return default
