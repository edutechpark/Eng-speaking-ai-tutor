"""Agent 10 — Assessment / Rubric.

Judges a session's Can-Do attempt on a 4-axis rubric (TASK/ACCURACY/FLUENCY/
PRONUNCIATION, 1..4) and emits a MasteryVerdict.

Architecture mirror of Agent 5 (Curriculum):
  - LLM (Opus, DEEP tier) proposes free-form scores + rationale.
  - Server applies a hard threshold gate (``is_mastery``) — the LLM cannot
    declare mastery on its own; both conditions must hold:
        scores[task] >= TASK_MASTERY_MIN  AND  every other axis >= PASSING.
  - All structured output failures fall back to "not mastered" + low scores.
    Conservative by design (Bloom mastery learning).

Cross-context bonus: when the learner has already produced this scenario's
key expressions in OTHER scenarios (signal from the SrsStore), the LLM is
told so it can credit transfer instead of demanding redundant practice. The
hard gate still applies.
"""
from __future__ import annotations

import json
import logging
from typing import Dict, List

from app.assessment.schema import (
    MasteryVerdict, RubricAxis, SessionPerformance, is_mastery,
)
from app.llm.client import CacheBlock, LLMClient, Message
from app.llm.json_utils import extract_json
from app.llm.models import Tier

log = logging.getLogger("agent.assessment")

_SYSTEM = """You are a CEFR speaking-performance examiner for an adult Korean \
learner of English. You will score ONE session on a 4-axis rubric.

Rubric (each axis 1..4):
- task:          1 unable, 2 partial with help, 3 mostly accomplished with lapses,
                 4 accomplished the Can-Do without prompting.
- accuracy:      grammar / word-choice correctness vs. CEFR target.
- fluency:       smoothness, pace, recovery from hesitations.
- pronunciation: comprehensibility. If audio scores are absent, infer cautiously
                 from spelling/word choice; lean low when uncertain.

Return STRICT JSON only:
{{
  "scores": {{"task": 1..4, "accuracy": 1..4, "fluency": 1..4, "pronunciation": 1..4}},
  "missing": ["<짧은 한국어 한 줄, 1~3개>"],
  "rationale_ko": "<2~3문장 한국어 근거. 학습자 발화 한 구절을 인용할 것.>"
}}

Rules:
- Be CONSERVATIVE. Adult learners gain more from honest 3 than inflated 4.
- Cite at least one specific utterance feature in rationale_ko.
- "missing" should be actionable, not vague ("관사 사용 일관성" > "문법").
- Do NOT declare mastery — the server applies the threshold rule."""


class Assessment:
    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def judge(self, perf: SessionPerformance) -> MasteryVerdict:
        if not perf.turns:
            # Trivial empty session -> deterministic "not mastered" verdict.
            return self._safe_default(perf, reason_ko="발화 기록이 없어 평가할 수 없습니다.")

        payload = self._build_payload(perf)
        resp = await self._llm.complete(
            tier=Tier.DEEP,
            system=[CacheBlock(_SYSTEM, cache=True)],
            messages=[Message(role="user", content=payload)],
            max_tokens=600,
            temperature=0.1,            # near-deterministic for grading
        )
        return self._parse_and_gate(resp.text, perf)

    # ── prompt payload ─────────────────────────────────────────────────
    def _build_payload(self, perf: SessionPerformance) -> str:
        return json.dumps(
            {
                "scenario_id": perf.scenario_id,
                "cefr_target": perf.cefr_target,
                "can_do": perf.can_do,
                "used_expressions": perf.used_expressions,
                "prior_mastery_attempts": perf.prior_mastery_attempts,
                "turns": [
                    {"learner": t.learner_text, "pron_avg": t.pronunciation_avg}
                    for t in perf.turns
                ],
            },
            ensure_ascii=False,
        )

    # ── parse + threshold gate ─────────────────────────────────────────
    def _parse_and_gate(self, text: str, perf: SessionPerformance) -> MasteryVerdict:
        data = extract_json(text)
        if not isinstance(data, dict):
            return self._safe_default(perf, reason_ko="채점 결과 파싱 실패 — 보수적으로 미숙달.")

        raw_scores = data.get("scores") if isinstance(data.get("scores"), dict) else {}
        scores = {a.value: _coerce_score(raw_scores.get(a.value)) for a in RubricAxis}

        mastered = is_mastery(scores)        # server-side hard gate
        missing = [str(m) for m in (data.get("missing") or []) if m][:3]
        rationale = str(data.get("rationale_ko") or "").strip()

        # When the LLM gave a glowing rationale but the gate failed, surface why.
        if not mastered and not missing:
            missing = _infer_missing_from_scores(scores)

        return MasteryVerdict(
            scenario_id=perf.scenario_id,
            cefr_target=perf.cefr_target,
            scores=scores,
            mastered=mastered,
            missing=missing,
            rationale_ko=rationale or "이번 회차 수행에 대한 코멘트입니다.",
            next_check_after_days=3 if mastered else 1,
        )

    def _safe_default(self, perf: SessionPerformance, *, reason_ko: str) -> MasteryVerdict:
        scores = {a.value: 1 for a in RubricAxis}
        return MasteryVerdict(
            scenario_id=perf.scenario_id, cefr_target=perf.cefr_target,
            scores=scores, mastered=False, missing=["다시 한 번 시도해 보세요"],
            rationale_ko=reason_ko, next_check_after_days=1,
        )


# ── helpers ────────────────────────────────────────────────────────────
def _coerce_score(value) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        return 1
    return max(1, min(4, v))


def _infer_missing_from_scores(scores: Dict[str, int]) -> List[str]:
    labels = {
        "task": "과업 완수도", "accuracy": "정확성",
        "fluency": "유창성", "pronunciation": "발음",
    }
    weak = sorted(scores.items(), key=lambda kv: kv[1])[:2]
    return [f"{labels.get(axis, axis)} 보완 필요" for axis, score in weak if score < 4]
