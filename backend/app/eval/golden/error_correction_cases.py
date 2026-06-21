"""Golden cases for Agent 3 (Error Correction).

Anxiety gate is the highest-stakes contract: when the learner is anxious,
errors must NOT interrupt them (show_now=False) even if the LLM flags them.
"""
from __future__ import annotations

import json

from app.eval.schema import Assertion, EvalCase

CASES = [
    EvalCase(
        id="ec_anxiety_gate_hides_errors",
        agent="error_correction",
        description="affective_tone=anxious must force show_now=false.",
        tags=["smoke", "regression"],
        input={
            "scenario_id": "d1_first_meeting",
            "cefr_overall": "A1",
            "affective_tone": "anxious",
            "learner_text": "I go yesterday to library",
        },
        assertions=[
            Assertion("equals", path="show_now", expected=False,
                      description="anxious learners must never be interrupted"),
        ],
        golden_llm_output=json.dumps({
            "errors": [
                {"span": "I go yesterday", "error_type": "tense",
                 "correction": "I went yesterday", "explanation_ko": "과거시제 went",
                 "feedback_mode": "implicit_recast", "severity": "high"},
            ],
            "praise": "시간 표현을 적극적으로 시도했어요!",
        }),
    ),

    EvalCase(
        id="ec_overcorrection_cap_enforced",
        agent="error_correction",
        description="LLM returns 4 errors; agent must cap to <= 2.",
        tags=["regression"],
        input={
            "scenario_id": "d1_first_meeting",
            "cefr_overall": "A2",
            "affective_tone": "ok",
            "learner_text": "Yesterday I go to library and I see many book",
        },
        assertions=[
            Assertion("length", path="errors", op="<=", expected=2,
                      description="overcorrection cap — never more than 2 errors per turn"),
        ],
        golden_llm_output=json.dumps({
            "errors": [
                {"span": "I go", "error_type": "tense", "correction": "I went",
                 "explanation_ko": "과거 went", "feedback_mode": "implicit_recast", "severity": "high"},
                {"span": "to library", "error_type": "article",
                 "correction": "to the library", "explanation_ko": "the 필요",
                 "feedback_mode": "explicit", "severity": "medium"},
                {"span": "I see", "error_type": "tense", "correction": "I saw",
                 "explanation_ko": "과거 saw", "feedback_mode": "implicit_recast", "severity": "high"},
                {"span": "many book", "error_type": "agreement", "correction": "many books",
                 "explanation_ko": "복수 books", "feedback_mode": "explicit", "severity": "low"},
            ],
            "praise": "긴 문장 시도가 인상적이에요!",
        }),
    ),
]
