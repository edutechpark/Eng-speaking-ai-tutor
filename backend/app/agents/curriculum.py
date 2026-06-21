"""Agent 5 — Curriculum / Path.

Recommends ONE next activity given the learner's state and the catalog of
available scenarios. The LLM proposes; the agent enforces hard pedagogical
guards on top so we never serve a recommendation that violates ZPD/spiral
principles even if the model drifts:

  G1. scenario_id MUST be in the provided whitelist (no hallucinated ids).
  G2. target_cefr MUST be within ±1 step of the learner's CEFR (ZPD; no
      A1->B1 jumps that crater confidence).
  G3. include_srs_review forced TRUE when due_srs_count >= SRS_DUE_FORCE.
  G4. Cold start: if learner has done nothing yet, prefer the easiest
      scenario at the learner's level (a safe early win).

When the LLM output is unusable we fall back to a deterministic recommendation
(``_safe_default``) — never crash the caller, never show "no recommendation".

Pedagogy: AGENTS.md §Agent 5 — Backward Design, ZPD, 나선형 교육과정.
"""
from __future__ import annotations

import json
import logging
from typing import Dict, List, Optional

from app.content.schema import Scenario
from app.curriculum.schema import LearningState, NextActivity
from app.llm.client import CacheBlock, LLMClient, Message
from app.llm.json_utils import extract_json
from app.llm.models import Tier

log = logging.getLogger("agent.curriculum")

SRS_DUE_FORCE = 5         # >= this many due items => force SRS review into the activity
ALLOWED_CEFR = ("A1", "A2", "B1", "B2", "C1", "C2")
_CEFR_RANK: Dict[str, int] = {c: i for i, c in enumerate(ALLOWED_CEFR)}

_SYSTEM = """You are a curriculum sequencer for an adult Korean learner of English.

Recommend ONE next activity from the AVAILABLE_SCENARIOS list. Your job is
spiral, low-anxiety progression — not random variety.

Return STRICT JSON only:
{{
  "scenario_id": "<id from AVAILABLE_SCENARIOS>",
  "target_cefr": "A1|A2|B1|B2|C1|C2",
  "rationale_ko": "<짧은 한국어 근거 1~2문장>",
  "include_srs_review": true|false,
  "estimated_minutes": <integer 5..15>
}}

HARD RULES:
- scenario_id MUST appear in AVAILABLE_SCENARIOS — never invent ids.
- target_cefr MUST be within one step of learner_cefr ({learner_cefr}).
  No A1->B1 jumps. Stay in the ZPD.
- Prefer SPIRAL: pick a scenario that re-uses expressions the learner has
  already touched (so the brain consolidates).
- One activity per session. If due_srs_count >= {srs_force}, set
  include_srs_review=true.
- Cold start (no mastery yet): pick the easiest scenario at the learner's
  level so the first experience is a clear success.

rationale_ko: name ONE specific reason ("진단에서 약점이었던 과거시제 강화",
"호텔 시나리오 50% 진척 — 마무리"). No vague platitudes."""


class CurriculumPath:
    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def recommend_next(
        self, state: LearningState, available: List[Scenario]
    ) -> NextActivity:
        if not available:
            raise ValueError("no available scenarios to choose from")

        # G3 (server-side): SRS pressure overrides LLM choice.
        force_srs = state.due_srs_count >= SRS_DUE_FORCE
        by_id = {s.id: s for s in available}

        payload = self._build_user_payload(state, available)
        resp = await self._llm.complete(
            tier=Tier.BALANCED,
            system=[CacheBlock(
                _SYSTEM.format(learner_cefr=state.learner_cefr, srs_force=SRS_DUE_FORCE),
                cache=True,
            )],
            messages=[Message(role="user", content=payload)],
            max_tokens=300,
            temperature=0.2,
        )
        rec = self._parse_or_default(resp.text, by_id, state)
        # G3 (server-side enforcement, defense in depth):
        if force_srs:
            rec.include_srs_review = True
        # G2 (server-side enforcement): reject CEFR jumps even if the LLM
        # tried to slip one through.
        if _cefr_step_diff(rec.target_cefr, state.learner_cefr) > 1:
            log.warning(
                "curriculum.cefr_jump_rejected",
                extra={"data": {"learner": state.learner_cefr, "rec": rec.target_cefr}},
            )
            return self._safe_default(by_id, state, force_srs)
        return rec

    # ── prompt payload ────────────────────────────────────────────────
    def _build_user_payload(
        self, state: LearningState, available: List[Scenario]
    ) -> str:
        return json.dumps(
            {
                "learner_cefr": state.learner_cefr,
                "goal": state.goal,
                "due_srs_count": state.due_srs_count,
                "completed_scenario_ids": state.completed_scenario_ids,
                "mastery": [
                    {"scenario_id": m.scenario_id, "cefr": m.cefr,
                     "score_avg": m.score_avg, "mastered": m.mastered}
                    for m in state.mastery
                ],
                "recent_performance": {
                    "sessions_last_7d": state.recent.sessions_last_7d,
                    "avg_accuracy": state.recent.avg_accuracy,
                    "avg_fluency": state.recent.avg_fluency,
                },
                "AVAILABLE_SCENARIOS": [
                    {"id": s.id, "domain": s.domain, "title": s.title,
                     "cefr_target": s.cefr_target, "can_do": s.can_do,
                     "key_expressions": s.key_expressions}
                    for s in available
                ],
            },
            ensure_ascii=False,
        )

    # ── parse + guard (G1) ─────────────────────────────────────────────
    def _parse_or_default(
        self, text: str, by_id: Dict[str, Scenario], state: LearningState
    ) -> NextActivity:
        data = extract_json(text)
        if not isinstance(data, dict):
            return self._safe_default(by_id, state)

        sid = str(data.get("scenario_id", ""))
        scenario = by_id.get(sid)
        if scenario is None:
            # G1: hallucinated id -> fall back.
            return self._safe_default(by_id, state)

        target_cefr = str(data.get("target_cefr", scenario.cefr_target)).upper()
        if target_cefr not in ALLOWED_CEFR:
            target_cefr = scenario.cefr_target

        minutes = data.get("estimated_minutes", 7)
        try:
            minutes = max(5, min(15, int(minutes)))
        except (TypeError, ValueError):
            minutes = 7

        return NextActivity(
            domain=scenario.domain,
            scenario_id=scenario.id,
            target_cefr=target_cefr,
            rationale_ko=str(data.get("rationale_ko", "")).strip() or
                "지금 수준에서 자연스럽게 이어갈 다음 활동입니다.",
            include_srs_review=bool(data.get("include_srs_review", False)),
            estimated_minutes=minutes,
        )

    # ── deterministic fallback ─────────────────────────────────────────
    def _safe_default(
        self,
        by_id: Dict[str, Scenario],
        state: LearningState,
        force_srs: Optional[bool] = None,
    ) -> NextActivity:
        """Pick the lowest-domain scenario at the learner's CEFR that they
        have NOT completed yet. If everything at-level is done, step up to the
        easiest one at +1 (still within ZPD)."""
        completed = set(state.completed_scenario_ids)
        at_level = [
            s for s in by_id.values()
            if s.cefr_target == state.learner_cefr and s.id not in completed
        ]
        candidates = sorted(at_level, key=lambda s: (s.domain, s.id))
        if not candidates:
            up = [
                s for s in by_id.values()
                if _cefr_step_diff(s.cefr_target, state.learner_cefr) == 1
                and s.id not in completed
            ]
            candidates = sorted(up, key=lambda s: (s.domain, s.id))
        if not candidates:
            candidates = sorted(by_id.values(), key=lambda s: (s.domain, s.id))
        choice = candidates[0]
        return NextActivity(
            domain=choice.domain,
            scenario_id=choice.id,
            target_cefr=choice.cefr_target,
            rationale_ko="안전한 다음 단계로 자연스럽게 이어가요.",
            include_srs_review=bool(force_srs) or state.due_srs_count >= SRS_DUE_FORCE,
            estimated_minutes=7,
        )


def _cefr_step_diff(a: str, b: str) -> int:
    return abs(_CEFR_RANK.get(a.upper(), 0) - _CEFR_RANK.get(b.upper(), 0))
