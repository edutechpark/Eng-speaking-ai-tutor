"""Stdlib-only verification of Agent 5 (Curriculum/Path).

Covers the four hard guards from app/agents/curriculum.py:
  G1. Hallucinated scenario_id -> deterministic fallback.
  G2. CEFR jump > 1 step rejected -> fallback (no A1->B1).
  G3. due_srs_count >= SRS_DUE_FORCE forces include_srs_review=True even
      when the LLM omitted it.
  G4. Cold start picks the easiest at-level scenario.
Plus: BALANCED tier routing, scenario whitelist, sane minutes range,
malformed-JSON tolerance, in-memory mastery store basics.
"""
from __future__ import annotations

import json
import unittest

from app.agents.curriculum import CurriculumPath, SRS_DUE_FORCE
from app.content.registry import ALL_SCENARIOS
from app.curriculum.schema import (
    LearningState, MasteryRecord, RecentPerformance,
)
from app.curriculum.store import InMemoryMasteryStore
from app.llm.client import LLMResponse
from app.llm.models import Tier


class FakeLLM:
    def __init__(self, text: str = "{}") -> None:
        self.text = text
        self.calls = []

    async def complete(self, *, tier, system, messages, max_tokens=512, temperature=0.6):
        self.calls.append({"tier": tier, "temperature": temperature,
                           "user": messages[-1].content})
        return LLMResponse(text=self.text, model="fake")


SCENARIOS = list(ALL_SCENARIOS.values())


def _state(**overrides) -> LearningState:
    base = dict(
        learner_cefr="A2", goal="회화 자신감",
        mastery=[], recent=RecentPerformance(),
        due_srs_count=0, completed_scenario_ids=[],
    )
    base.update(overrides)
    return LearningState(**base)


class CurriculumAgentTest(unittest.IsolatedAsyncioTestCase):
    async def test_balanced_tier_and_valid_recommendation(self):
        llm = FakeLLM(json.dumps({
            "scenario_id": "d4_hotel_checkin",   # A2, matches learner
            "target_cefr": "A2",
            "rationale_ko": "여행 도메인 첫 진입, 안전한 A2.",
            "include_srs_review": False,
            "estimated_minutes": 8,
        }))
        rec = await CurriculumPath(llm).recommend_next(_state(), SCENARIOS)
        self.assertEqual(llm.calls[0]["tier"], Tier.BALANCED)
        # Low temp for stable structured output.
        self.assertLessEqual(llm.calls[0]["temperature"], 0.3)
        self.assertEqual(rec.scenario_id, "d4_hotel_checkin")
        self.assertEqual(rec.domain, 4)
        self.assertEqual(rec.target_cefr, "A2")
        self.assertEqual(rec.estimated_minutes, 8)

    async def test_g1_hallucinated_scenario_id_falls_back(self):
        llm = FakeLLM(json.dumps({
            "scenario_id": "d9_does_not_exist",
            "target_cefr": "A2",
            "rationale_ko": "x",
            "include_srs_review": False,
            "estimated_minutes": 7,
        }))
        rec = await CurriculumPath(llm).recommend_next(_state(), SCENARIOS)
        # Falls back to a real scenario at learner's level.
        self.assertIn(rec.scenario_id, ALL_SCENARIOS)
        self.assertEqual(rec.target_cefr, "A2")

    async def test_g2_cefr_jump_rejected(self):
        # LLM recommends B2 for an A1 learner — should fall back.
        llm = FakeLLM(json.dumps({
            "scenario_id": "d5_career_goals",
            "target_cefr": "B2",
            "rationale_ko": "x",
            "include_srs_review": False,
            "estimated_minutes": 7,
        }))
        rec = await CurriculumPath(llm).recommend_next(
            _state(learner_cefr="A1"), SCENARIOS
        )
        # Fallback never serves a >1-step jump.
        from app.agents.curriculum import _cefr_step_diff
        self.assertLessEqual(_cefr_step_diff(rec.target_cefr, "A1"), 1)

    async def test_g3_srs_pressure_forces_review(self):
        # LLM said include_srs_review=False but due count is high -> server forces it.
        llm = FakeLLM(json.dumps({
            "scenario_id": "d1_first_meeting",
            "target_cefr": "A1",
            "rationale_ko": "x",
            "include_srs_review": False,
            "estimated_minutes": 7,
        }))
        rec = await CurriculumPath(llm).recommend_next(
            _state(learner_cefr="A1", due_srs_count=SRS_DUE_FORCE + 1), SCENARIOS
        )
        self.assertTrue(rec.include_srs_review)

    async def test_g4_cold_start_picks_easiest_at_level(self):
        # Empty mastery + completed -> _safe_default-style choice. Fake LLM
        # returns garbage so we exercise the fallback path explicitly.
        rec = await CurriculumPath(FakeLLM("not json")).recommend_next(
            _state(learner_cefr="A1", completed_scenario_ids=[]), SCENARIOS
        )
        # Must be an A1 scenario (the only at-level option for A1 in the catalog).
        chosen = ALL_SCENARIOS[rec.scenario_id]
        self.assertEqual(chosen.cefr_target, "A1",
                         "cold-start A1 learner should land on an A1 scenario")

    async def test_minutes_clamped_to_5_15(self):
        llm = FakeLLM(json.dumps({
            "scenario_id": "d2_office_hours", "target_cefr": "B1",
            "rationale_ko": "x", "include_srs_review": False,
            "estimated_minutes": 90,                # absurd
        }))
        rec = await CurriculumPath(llm).recommend_next(
            _state(learner_cefr="B1"), SCENARIOS
        )
        self.assertLessEqual(rec.estimated_minutes, 15)
        self.assertGreaterEqual(rec.estimated_minutes, 5)

    async def test_completed_scenarios_passed_to_llm(self):
        llm = FakeLLM(json.dumps({
            "scenario_id": "d3_movie_talk", "target_cefr": "B1",
            "rationale_ko": "x", "include_srs_review": False,
            "estimated_minutes": 7,
        }))
        await CurriculumPath(llm).recommend_next(
            _state(learner_cefr="B1",
                   completed_scenario_ids=["d3_hobby_talk", "d3_making_plans"],
                   mastery=[MasteryRecord("d3_hobby_talk", "A1", 90.0, True)]),
            SCENARIOS,
        )
        payload = llm.calls[0]["user"]
        self.assertIn("d3_hobby_talk", payload)
        self.assertIn("d3_making_plans", payload)


class MasteryStoreTest(unittest.TestCase):
    def test_record_and_list_per_learner(self):
        store = InMemoryMasteryStore()
        store.record("u1", MasteryRecord("d1_first_meeting", "A1", 85.0, True))
        store.record("u1", MasteryRecord("d1_daily_routine", "A1", 60.0, False))
        store.record("u2", MasteryRecord("d2_office_hours", "B1", 70.0, False))
        self.assertEqual(len(store.list("u1")), 2)
        self.assertEqual(len(store.list("u2")), 1)
        self.assertEqual(set(store.completed_scenario_ids("u1")),
                         {"d1_first_meeting", "d1_daily_routine"})

    def test_record_is_idempotent_per_scenario(self):
        store = InMemoryMasteryStore()
        store.record("u1", MasteryRecord("d1_first_meeting", "A1", 50.0, False))
        store.record("u1", MasteryRecord("d1_first_meeting", "A1", 88.0, True))
        rows = store.list("u1")
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].mastered)
        self.assertEqual(rows[0].score_avg, 88.0)


if __name__ == "__main__":
    unittest.main()
