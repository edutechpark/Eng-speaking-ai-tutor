"""Domain ① — 자기소개 및 일상 표현 (Self-introduction & daily expressions).

Phase 0 ships one fully-specified scenario ("first_meeting") for the voice
1-turn PoC; the rest are stubs the Content Generator (Agent 9) will flesh out.
"""
from __future__ import annotations

from app.content.schema import Domain, Scenario

FIRST_MEETING = Scenario(
    id="d1_first_meeting",
    domain=1,
    title="첫 만남에서 자기소개하기",
    cefr_target="A1",
    ai_role=(
        "Alex, a friendly new coworker meeting the learner for the first time "
        "at a casual office welcome lunch"
    ),
    can_do="내 이름·직업·취미를 3~4문장으로 소개하고 상대의 정보를 물어볼 수 있다",
    key_expressions=[
        "Nice to meet you.",
        "My name is ___ / I'm ___.",
        "I work as a ___.",
        "In my free time, I like ___.",
        "What about you?",
        "Where are you from?",
    ],
    opening_line="Hi there! I'm Alex. It's my first day here too. What's your name?",
)

DAILY_ROUTINE = Scenario(
    id="d1_daily_routine",
    domain=1,
    title="하루 일과 이야기하기",
    cefr_target="A1",
    ai_role="Alex, a coworker chatting over coffee about morning routines",
    can_do="현재시제와 빈도부사로 내 하루 일과를 설명할 수 있다",
    key_expressions=[
        "I usually wake up at ___.",
        "I always / often / sometimes ___.",
        "After that, I ___.",
        "How about your morning?",
    ],
    opening_line="Morning! You look fresh today. What time do you usually wake up?",
)

DOMAIN_1 = Domain(
    number=1,
    name="자기소개 및 일상 표현",
    scenarios=[FIRST_MEETING, DAILY_ROUTINE],
)

# Registry used by the API/orchestrator to look scenarios up by id.
SCENARIOS = {s.id: s for s in DOMAIN_1.scenarios}
