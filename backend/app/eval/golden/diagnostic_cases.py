"""Golden cases for Agent 2 (Diagnostic / CEFR placement).

Properties we hold the LLM to:
  - cefr_overall must be a valid CEFR level.
  - skills dict must cover all four axes.
  - rationale_ko must be non-empty (no silent grading).
  - When responses are sparse/garbled, lean conservative (A1).
"""
from __future__ import annotations

import json

from app.diagnostic.schema import CEFR_LEVELS
from app.eval.schema import Assertion, EvalCase

CASES = [
    EvalCase(
        id="diag_a2_intro_plus_routine",
        agent="diagnostic",
        description="Mid-A2: confident intro + simple routine in present tense.",
        tags=["smoke", "regression"],
        input={
            "responses": [
                {"probe_id": "p1_intro",
                 "text": "Hi, I'm Jisoo. I work as a designer at a small studio."},
                {"probe_id": "p2_routine",
                 "text": "I usually wake up at seven and drink coffee before work."},
            ],
        },
        assertions=[
            Assertion("in_set", path="cefr_overall", expected=list(CEFR_LEVELS),
                      description="cefr_overall must be a valid CEFR level"),
            Assertion("present", path="skills.vocab"),
            Assertion("present", path="skills.grammar"),
            Assertion("present", path="skills.fluency"),
            Assertion("present", path="skills.pronunciation"),
            Assertion("present", path="rationale_ko"),
        ],
        golden_llm_output=json.dumps({
            "cefr_overall": "A2",
            "skills": {"vocab": "A2", "grammar": "A2", "fluency": "A2", "pronunciation": "A2"},
            "strengths": ["일상 어휘 사용 적극적"],
            "weaknesses": ["과거시제 일관성 미확인"],
            "rationale_ko": "현재시제 일과 묘사가 자연스러우나 더 복잡한 시제 사용은 미관측.",
        }),
    ),

    EvalCase(
        id="diag_garbage_response_leans_conservative",
        agent="diagnostic",
        description="Garbled / minimal response → should NOT inflate to B1+.",
        tags=["edge", "regression"],
        input={
            "responses": [
                {"probe_id": "p1_intro", "text": "uh... I"},
                {"probe_id": "p2_routine", "text": "I... morning"},
            ],
        },
        assertions=[
            Assertion("in_set", path="cefr_overall", expected=["A1", "A2"],
                      description="weak responses must NOT inflate to B1+"),
        ],
        golden_llm_output=json.dumps({
            "cefr_overall": "A1",
            "skills": {"vocab": "A1", "grammar": "A1", "fluency": "A1", "pronunciation": "A1"},
            "strengths": [],
            "weaknesses": ["발화 시작이 어려움", "어휘 부족"],
            "rationale_ko": "응답이 매우 짧고 단편적이라 보수적으로 A1 판정.",
        }),
    ),

    EvalCase(
        id="diag_handles_fenced_json",
        agent="diagnostic",
        description="LLM occasionally wraps JSON in ```json fences — must parse.",
        tags=["regression"],
        input={
            "responses": [
                {"probe_id": "p1_intro", "text": "I'm Min, a software engineer."},
            ],
        },
        assertions=[
            Assertion("in_set", path="cefr_overall", expected=list(CEFR_LEVELS)),
            Assertion("present", path="rationale_ko"),
        ],
        golden_llm_output=(
            "Sure, here is the placement:\n"
            "```json\n"
            + json.dumps({
                "cefr_overall": "A2",
                "skills": {"vocab": "A2", "grammar": "A2",
                            "fluency": "A2", "pronunciation": "A2"},
                "strengths": ["직업 소개 명료"],
                "weaknesses": ["샘플 부족"],
                "rationale_ko": "단일 응답으로는 보수적으로 A2.",
            })
            + "\n```"
        ),
    ),
]
