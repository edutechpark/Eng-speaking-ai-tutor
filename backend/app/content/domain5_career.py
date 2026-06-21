"""Domain ⑤ — 진로 및 미래계획 관련 대화 (career & future plans).

Pedagogy focus per DEVELOPMENT_PLAN §4: 미래시제 · 조건문 · 강조 · 전문 어휘.
Goal: "경력 목표와 강점을 1분간 말할 수 있다" — high-stakes professional
contexts where adult learners feel the most pressure; the AI partner's
non-judgmental practice lowers the affective filter before the real interview.

Spirals with Domain ① (self-introduction) by re-using introduction patterns in
a professional register.
"""
from __future__ import annotations

from app.content.schema import Domain, Scenario

NETWORKING_INTRO = Scenario(
    id="d5_networking_intro",
    domain=5,
    title="네트워킹 — 1분 자기소개·강점 말하기",
    cefr_target="A2",
    ai_role="Daniel, a fellow attendee at a tech meetup making small talk",
    can_do="이름·하는 일·한 가지 강점을 자연스러운 1분 자기소개로 말할 수 있다",
    key_expressions=[
        "Hi, I'm ___. I work as a ___ at ___.",
        "What I do mostly is ___.",
        "I'm especially good at ___.",
        "Recently I've been working on ___.",
        "What about you — what do you do?",
        "Nice to meet you — let's stay in touch.",
    ],
    opening_line=(
        "Hi! I don't think we've met — I'm Daniel. What brings you to the meetup tonight?"
    ),
)

JOB_INTERVIEW = Scenario(
    id="d5_job_interview",
    domain=5,
    title="채용 면접 — '왜 이 회사인가요?'",
    cefr_target="B1",
    ai_role=(
        "Linda, a warm but probing hiring manager conducting an English screening "
        "interview for a mid-level role"
    ),
    can_do="회사·역할에 대한 관심을 구체적 사례·강점과 연결해 2~3문장으로 답할 수 있다",
    key_expressions=[
        "Thanks for the question.",
        "What attracts me to this role is ___.",
        "In my last position, I ___.",
        "I'd bring ___ to the team because ___.",
        "Could you tell me more about ___?",
        "I'm particularly interested in how your team approaches ___.",
    ],
    opening_line=(
        "Thanks for joining today. To start — could you tell me, in your own words, "
        "why you're interested in this role with us?"
    ),
)

CAREER_GOALS = Scenario(
    id="d5_career_goals",
    domain=5,
    title="5년 후 — 커리어 코치와 미래 계획 이야기",
    cefr_target="B1",
    ai_role="Sam, a supportive career coach asking about your 5-year plan",
    can_do="조건문·미래시제를 사용해 5년 계획과 그 이유를 명확히 설명할 수 있다",
    key_expressions=[
        "In five years, I'd like to ___.",
        "To get there, I'm planning to ___.",
        "If everything goes well, I hope to ___.",
        "What matters most to me is ___.",
        "One area I want to grow in is ___.",
        "I'm still figuring out ___, to be honest.",
    ],
    opening_line=(
        "So let's zoom out a bit. If we fast-forward five years, "
        "where would you ideally like to be — and why?"
    ),
)

DOMAIN_5 = Domain(
    number=5,
    name="진로 및 미래계획",
    scenarios=[NETWORKING_INTRO, JOB_INTERVIEW, CAREER_GOALS],
)

SCENARIOS = {s.id: s for s in DOMAIN_5.scenarios}
