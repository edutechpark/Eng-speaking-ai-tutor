"""Domain ② — 대학생활 및 수업 관련 대화 (university life & classes).

Backward Design — each scenario specifies Can-Do, target CEFR, AI role, key
expressions, and an opening line. Adult learners include grad students,
returning learners, and study-abroad preparers (see DEVELOPMENT_PLAN §2.1).
"""
from __future__ import annotations

from app.content.schema import Domain, Scenario

COURSE_REGISTRATION = Scenario(
    id="d2_course_registration",
    domain=2,
    title="수강 상담 — 교양 수업 추천 요청",
    cefr_target="A2",
    ai_role="Dr. Han, an academic advisor in an English-medium consultation",
    can_do="자신의 관심사·일정을 설명하고 적절한 수업을 추천받을 수 있다",
    key_expressions=[
        "I'm interested in ___.",
        "Could you recommend a course about ___?",
        "I'm available on ___ mornings.",
        "What are the prerequisites?",
        "How is the grade calculated?",
    ],
    opening_line=(
        "Hi, please come in. So, what kind of course are you hoping to take this semester?"
    ),
)

PRESENTATION_QA = Scenario(
    id="d2_presentation_qa",
    domain=2,
    title="발표 후 질의응답 받기",
    cefr_target="B1",
    ai_role="Sam, a classmate asking polite follow-up questions after your presentation",
    can_do="발표 내용에 대한 질문에 정중하게 답하고 의견을 덧붙일 수 있다",
    key_expressions=[
        "That's a great question.",
        "What I mean is ___.",
        "Could you repeat the question, please?",
        "Let me think about that for a moment.",
        "In my opinion, ___.",
    ],
    opening_line=(
        "Thanks for the presentation! I had a quick question — could you say more about "
        "the main result on slide three?"
    ),
)

OFFICE_HOURS = Scenario(
    id="d2_office_hours",
    domain=2,
    title="교수 면담 — 과제 마감 연장 요청",
    cefr_target="B1",
    ai_role="Professor Lee, willing but firm, during office hours",
    can_do="이유를 설명하며 마감 연장을 정중하게 요청하고 대안을 협의할 수 있다",
    key_expressions=[
        "I'd like to ask about the deadline for ___.",
        "I'm having difficulty with ___ because ___.",
        "Would it be possible to extend it to ___?",
        "I really appreciate your understanding.",
        "What would you suggest?",
    ],
    opening_line="Come in! What can I help you with today?",
)

DOMAIN_2 = Domain(
    number=2,
    name="대학생활 및 수업",
    scenarios=[COURSE_REGISTRATION, PRESENTATION_QA, OFFICE_HOURS],
)

SCENARIOS = {s.id: s for s in DOMAIN_2.scenarios}
