"""Placement probe bank.

Five probes spanning A1→B1 (Phase 0 target range). Ordered by difficulty so
the learner experiences a gentle ramp; if early responses are confidently
above target, the agent can short-circuit (handled in diagnostic.py).
Expand for B2+ in later phases.
"""
from __future__ import annotations

from typing import List

from app.diagnostic.schema import Probe

PROBES: List[Probe] = [
    Probe(
        id="p1_intro",
        cefr_target="A1",
        skill="fluency",
        prompt_en="Hi! Can you tell me your name and what you do for work or study?",
        instruction_ko="이름과 하는 일을 1~2문장으로 말해보세요.",
    ),
    Probe(
        id="p2_routine",
        cefr_target="A2",
        skill="grammar",
        prompt_en="Could you describe what you usually do in the morning before work?",
        instruction_ko="아침 일과를 시간 순서대로 설명해보세요.",
    ),
    Probe(
        id="p3_past",
        cefr_target="A2",
        skill="grammar",
        prompt_en="What did you do last weekend? Tell me one thing in detail.",
        instruction_ko="지난 주말에 한 일 한 가지를 자세히 말해보세요.",
    ),
    Probe(
        id="p4_opinion",
        cefr_target="B1",
        skill="vocab",
        prompt_en=(
            "Some people prefer working from home, others prefer the office. "
            "Which do you prefer and why?"
        ),
        instruction_ko="이유 두 가지를 들어 자신의 선호를 설명해보세요.",
    ),
    Probe(
        id="p5_hypothetical",
        cefr_target="B1",
        skill="grammar",
        prompt_en=(
            "If you could live in any country for one year, where would you go, "
            "and what would you do there?"
        ),
        instruction_ko="조건문(would, could)을 사용해 답해보세요.",
    ),
]

PROBES_BY_ID = {p.id: p for p in PROBES}
