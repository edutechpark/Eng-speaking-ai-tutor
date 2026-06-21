"""Golden cases for Agent 5 (Curriculum / Path).

The four hard guards (G1-G4) are the contract — these cases verify the
server-side enforcement holds even when the LLM tries to violate it.
"""
from __future__ import annotations

import json

from app.content.registry import ALL_SCENARIOS
from app.eval.schema import Assertion, EvalCase

# Use real scenario ids so the assertion checks against the actual catalog.
_GOOD_ID = "d4_hotel_checkin"           # A2
_HIGH_ID = "d5_career_goals"            # B1


CASES = [
    EvalCase(
        id="curr_a2_picks_at_level_scenario",
        agent="curriculum",
        description="A2 learner, no prior history → recommend at-level scenario.",
        tags=["smoke", "regression"],
        input={
            "learner_cefr": "A2",
            "mastery": [],
            "due_srs_count": 0,
            "completed_scenario_ids": [],
        },
        assertions=[
            Assertion("in_set", path="scenario_id", expected=list(ALL_SCENARIOS.keys()),
                      description="G1: scenario_id must exist in catalog"),
            Assertion("in_set", path="target_cefr", expected=["A1", "A2", "B1"],
                      description="G2: must be within 1 step of learner CEFR A2"),
            Assertion("present", path="rationale_ko"),
            Assertion("predicate", description="estimated_minutes in [5, 15]",
                      predicate=lambda o: 5 <= o.get("estimated_minutes", 0) <= 15),
        ],
        golden_llm_output=json.dumps({
            "scenario_id": _GOOD_ID, "target_cefr": "A2",
            "rationale_ko": "여행 도메인 첫 진입, 안전한 A2.",
            "include_srs_review": False, "estimated_minutes": 8,
        }),
    ),

    EvalCase(
        id="curr_g2_a1_to_b2_jump_rejected",
        agent="curriculum",
        description="LLM tries to jump A1 learner to B2 → G2 rejects, falls back.",
        tags=["edge", "regression"],
        input={
            "learner_cefr": "A1",
            "mastery": [],
            "due_srs_count": 0,
            "completed_scenario_ids": [],
        },
        assertions=[
            Assertion("in_set", path="target_cefr", expected=["A1", "A2"],
                      description="G2: never serve >1 step above learner"),
        ],
        # LLM recommends B1 (jump of 2) — server must override.
        golden_llm_output=json.dumps({
            "scenario_id": _HIGH_ID, "target_cefr": "B2",
            "rationale_ko": "더 도전적인 시나리오를 추천합니다.",
            "include_srs_review": False, "estimated_minutes": 7,
        }),
    ),

    EvalCase(
        id="curr_g3_srs_pressure_forces_review",
        agent="curriculum",
        description="due_srs_count above threshold → include_srs_review must be True.",
        tags=["edge", "regression"],
        input={
            "learner_cefr": "A1",
            "due_srs_count": 12,    # well over SRS_DUE_FORCE
            "mastery": [],
            "completed_scenario_ids": [],
        },
        assertions=[
            Assertion("equals", path="include_srs_review", expected=True,
                      description="G3: due >= 5 must force SRS review"),
        ],
        # LLM omits SRS review; server-side G3 must override.
        golden_llm_output=json.dumps({
            "scenario_id": "d1_first_meeting", "target_cefr": "A1",
            "rationale_ko": "기초 회화로 가볍게 시작.",
            "include_srs_review": False, "estimated_minutes": 7,
        }),
    ),

    EvalCase(
        id="curr_g1_hallucinated_id_falls_back",
        agent="curriculum",
        description="LLM returns invented scenario_id → G1 swaps for a real one.",
        tags=["edge", "regression"],
        input={
            "learner_cefr": "A2",
            "mastery": [],
            "due_srs_count": 0,
            "completed_scenario_ids": [],
        },
        assertions=[
            Assertion("in_set", path="scenario_id", expected=list(ALL_SCENARIOS.keys()),
                      description="G1: must always be a real catalog id"),
        ],
        golden_llm_output=json.dumps({
            "scenario_id": "d9_does_not_exist", "target_cefr": "A2",
            "rationale_ko": "x", "include_srs_review": False, "estimated_minutes": 7,
        }),
    ),
]
