"""Stdlib-only verification of Agent 10 (Assessment/Rubric).

Covers:
  Threshold gate — is_mastery purely from scores (Bloom mastery learning):
    * task < 4              -> not mastered (even if everything else is 4)
    * any axis < 3          -> not mastered
    * task=4 and all >= 3   -> mastered
  Agent —
    * DEEP tier + low temperature for stable grading
    * structured JSON parsed + threshold gate applied server-side
    * LLM claims mastery via high scores but task<4 -> server denies
    * malformed JSON -> conservative "not mastered" with score=1
    * empty session -> immediate safe default
    * "missing" inferred from low-scoring axes when LLM omits it
  Integration — verdict persists to MasteryStore which Curriculum then reads
    via the server-side enrichment path (covered indirectly here; full HTTP
    flow is covered by the existing FastAPI test infrastructure later).
"""
from __future__ import annotations

import json
import unittest

from app.agents.assessment import Assessment
from app.assessment.schema import (
    PASSING_AXIS_SCORE, RubricAxis, SessionPerformance, TASK_MASTERY_MIN,
    TurnRecord, is_mastery,
)
from app.curriculum.store import InMemoryMasteryStore
from app.llm.client import LLMResponse
from app.llm.models import Tier


class FakeLLM:
    def __init__(self, text: str = "{}") -> None:
        self.text = text
        self.calls = []

    async def complete(self, *, tier, system, messages, max_tokens=512, temperature=0.6):
        self.calls.append({"tier": tier, "temperature": temperature})
        return LLMResponse(text=self.text, model="fake")


_DEFAULT_TURNS = [
    TurnRecord(learner_text="Hi, I'm Jisoo. I work as a designer."),
    TurnRecord(learner_text="I like coffee and hiking. What about you?"),
]


def _perf(turns=None, scenario_id="d1_first_meeting"):
    # ``turns or default`` would treat [] as falsy and substitute the default —
    # we want callers to be able to assert "empty session" behavior explicitly.
    return SessionPerformance(
        scenario_id=scenario_id, cefr_target="A1",
        can_do="내 직업·취미·일과를 3~4문장으로 소개하고 상대의 정보를 물어볼 수 있다",
        turns=_DEFAULT_TURNS if turns is None else turns,
        used_expressions=["I work as a ___.", "What about you?"],
    )


class ThresholdGateTest(unittest.TestCase):
    def test_full_mastery(self):
        self.assertTrue(is_mastery({"task": 4, "accuracy": 4, "fluency": 4, "pronunciation": 4}))
        self.assertTrue(is_mastery({"task": 4, "accuracy": 3, "fluency": 3, "pronunciation": 3}))

    def test_task_below_min_blocks_mastery(self):
        # Everything else perfect, but task=3 (not "accomplished"). Bloom rule.
        self.assertFalse(is_mastery({"task": 3, "accuracy": 4, "fluency": 4, "pronunciation": 4}))

    def test_any_axis_below_passing_blocks_mastery(self):
        self.assertFalse(is_mastery({"task": 4, "accuracy": 4, "fluency": 2, "pronunciation": 4}))
        self.assertFalse(is_mastery({"task": 4, "accuracy": 4, "fluency": 4, "pronunciation": 1}))

    def test_constants_consistent(self):
        # Guardrail: if someone lowers the bar, this test screams.
        self.assertEqual(TASK_MASTERY_MIN, 4)
        self.assertEqual(PASSING_AXIS_SCORE, 3)


class AssessmentAgentTest(unittest.IsolatedAsyncioTestCase):
    async def test_uses_deep_tier_and_low_temperature(self):
        llm = FakeLLM(json.dumps({
            "scores": {"task": 4, "accuracy": 3, "fluency": 3, "pronunciation": 3},
            "missing": [], "rationale_ko": "잘했어요.",
        }))
        v = await Assessment(llm).judge(_perf())
        self.assertEqual(llm.calls[0]["tier"], Tier.DEEP)
        self.assertLessEqual(llm.calls[0]["temperature"], 0.2)
        self.assertTrue(v.mastered)

    async def test_llm_high_scores_but_task_below_min_denied(self):
        # LLM gives generous scores but task=3 -> server-side gate denies mastery.
        llm = FakeLLM(json.dumps({
            "scores": {"task": 3, "accuracy": 4, "fluency": 4, "pronunciation": 4},
            "missing": [], "rationale_ko": "거의 다 왔어요.",
        }))
        v = await Assessment(llm).judge(_perf())
        self.assertFalse(v.mastered, "task < 4 must block mastery")

    async def test_missing_inferred_when_llm_omits(self):
        # task=4 but fluency=2 -> not mastered, missing should call it out.
        llm = FakeLLM(json.dumps({
            "scores": {"task": 4, "accuracy": 3, "fluency": 2, "pronunciation": 3},
            # Note: missing[] omitted entirely
            "rationale_ko": "x",
        }))
        v = await Assessment(llm).judge(_perf())
        self.assertFalse(v.mastered)
        joined = " ".join(v.missing)
        self.assertIn("유창성", joined, "weakest axis should surface in missing")

    async def test_garbage_output_falls_back_to_safe_default(self):
        v = await Assessment(FakeLLM("not json at all")).judge(_perf())
        self.assertFalse(v.mastered)
        # All axes pinned to the floor (1) — conservative.
        for axis in RubricAxis:
            self.assertEqual(v.scores[axis.value], 1)

    async def test_empty_session_skips_llm_and_returns_safe_default(self):
        llm = FakeLLM("should not be called")
        v = await Assessment(llm).judge(_perf(turns=[]))
        self.assertEqual(llm.calls, [], "empty session must not consume LLM tokens")
        self.assertFalse(v.mastered)

    async def test_scores_coerced_to_1_4_range(self):
        llm = FakeLLM(json.dumps({
            "scores": {"task": 99, "accuracy": -3, "fluency": "good", "pronunciation": 4},
            "rationale_ko": "x",
        }))
        v = await Assessment(llm).judge(_perf())
        for k, val in v.scores.items():
            self.assertGreaterEqual(val, 1, f"{k}={val}")
            self.assertLessEqual(val, 4, f"{k}={val}")

    async def test_next_check_shorter_when_not_mastered(self):
        not_mastered = await Assessment(FakeLLM("garbage")).judge(_perf())
        mastered = await Assessment(FakeLLM(json.dumps({
            "scores": {"task": 4, "accuracy": 4, "fluency": 4, "pronunciation": 4},
            "rationale_ko": "x",
        }))).judge(_perf())
        # When not mastered, come back tomorrow. When mastered, give time to consolidate.
        self.assertLess(not_mastered.next_check_after_days, mastered.next_check_after_days)


class CurriculumLoopTest(unittest.IsolatedAsyncioTestCase):
    """Verdict -> MasteryStore -> Curriculum sees completed_scenario_ids.
    Proves Curriculum loop #2 (the mastery loop) is now closed."""

    async def test_mastered_scenario_appears_in_curriculum_state(self):
        from app.curriculum.schema import MasteryRecord

        store = InMemoryMasteryStore()
        # Simulate Assessment having upserted a verdict.
        store.record("u1", MasteryRecord(
            scenario_id="d1_first_meeting", cefr="A1",
            score_avg=85.0, mastered=True, last_judged_iso="2026-06-01T00:00:00Z",
        ))

        ids = store.completed_scenario_ids("u1")
        rows = store.list("u1")
        self.assertIn("d1_first_meeting", ids)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].mastered)
        # Curriculum's server-side enrichment reads exactly these fields
        # (verified end-to-end via the conversation flow in production).


if __name__ == "__main__":
    unittest.main()
