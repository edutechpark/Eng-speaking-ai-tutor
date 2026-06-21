"""Golden cases for Agent 10 (Assessment / Rubric).

The Bloom-mastery server-side gate is the contract. The LLM is allowed to
score generously; the gate is what decides ``mastered``.
"""
from __future__ import annotations

import json

from app.eval.schema import Assertion, EvalCase


CASES = [
    EvalCase(
        id="assess_full_mastery_passes_gate",
        agent="assessment",
        description="task=4 AND all axes >= 3 → mastered=True.",
        tags=["smoke", "regression"],
        input={
            "scenario_id": "d1_first_meeting",
            "learner_turns": [
                "Hi, I'm Jisoo. I'm a UX designer.",
                "I love hiking on weekends. What do you do?",
            ],
            "used_expressions": ["Nice to meet you.", "What about you?"],
        },
        assertions=[
            Assertion("equals", path="mastered", expected=True),
            Assertion("predicate", description="scores.task == 4",
                      predicate=lambda o: o.get("scores", {}).get("task") == 4),
            Assertion("present", path="rationale_ko"),
        ],
        golden_llm_output=json.dumps({
            "scores": {"task": 4, "accuracy": 3, "fluency": 4, "pronunciation": 3},
            "missing": [],
            "rationale_ko": "자기소개와 역질문이 자연스럽게 이어졌고 'What about you?'를 정확히 사용함.",
        }),
    ),

    EvalCase(
        id="assess_task_3_blocks_mastery",
        agent="assessment",
        description="Bloom: task < 4 must block mastery even with perfect other axes.",
        tags=["edge", "regression"],
        input={
            "scenario_id": "d1_first_meeting",
            "learner_turns": ["Hi.", "I'm okay."],
            "used_expressions": [],
        },
        assertions=[
            Assertion("equals", path="mastered", expected=False),
            Assertion("length", path="missing", op=">=", expected=1,
                      description="missing must surface concrete next steps"),
        ],
        golden_llm_output=json.dumps({
            # LLM tries to give credit elsewhere but task=3 -> server gate fires.
            "scores": {"task": 3, "accuracy": 4, "fluency": 4, "pronunciation": 4},
            "missing": ["과업 완수도 — 자기소개 문장 부족"],
            "rationale_ko": "다른 축은 양호하나 자기소개가 충분히 전개되지 않음.",
        }),
    ),

    EvalCase(
        id="assess_garbage_fallback",
        agent="assessment",
        description="Garbage LLM output → conservative not-mastered + safe defaults.",
        tags=["edge"],
        input={
            "scenario_id": "d1_first_meeting",
            "learner_turns": ["Hello."],
            "used_expressions": [],
        },
        assertions=[
            Assertion("equals", path="mastered", expected=False),
            Assertion("predicate", description="all axis scores at floor (1)",
                      predicate=lambda o: all(
                          v == 1 for v in (o.get("scores") or {}).values()
                      )),
        ],
        golden_llm_output="not json at all — this is what flaky outputs look like",
    ),
]
