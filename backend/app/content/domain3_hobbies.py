"""Domain ③ — 취미, 관심사 및 교우관계 대화 (hobbies, interests, peers).

Pedagogy focus per DEVELOPMENT_PLAN §4: like/prefer · 과거시제 · 이유설명 ·
맞장구. Goal: "관심사로 5턴 이상 대화를 이어갈 수 있다" (sustained turn-taking).
Spiral with Domain ①: re-uses introduction expressions in a friend context.
"""
from __future__ import annotations

from app.content.schema import Domain, Scenario

HOBBY_TALK = Scenario(
    id="d3_hobby_talk",
    domain=3,
    title="취미 이야기 — 친구와 카페에서",
    cefr_target="A1",
    ai_role="Mina, a friendly classmate chatting over coffee about weekend hobbies",
    can_do="좋아하는 취미를 소개하고 상대 취미에 공감하며 5턴 이상 대화할 수 있다",
    key_expressions=[
        "I really like ___.",
        "How often do you ___?",
        "Oh, that sounds fun!",
        "I'm into ___ too.",
        "What kind of ___ do you like?",
        "Me too! / Same here.",
    ],
    opening_line="So, what do you usually do on weekends? I'm always looking for new hobbies.",
)

MAKING_PLANS = Scenario(
    id="d3_making_plans",
    domain=3,
    title="주말 약속 잡기 — 시간·장소 조율",
    cefr_target="A2",
    ai_role="Jay, a close friend trying to find a time to meet this weekend",
    can_do="시간·장소 후보를 제안하고 친구와 조율해 약속을 확정할 수 있다",
    key_expressions=[
        "Are you free on ___?",
        "How about ___?",
        "I'm afraid I can't, I have ___.",
        "Let's meet at ___ around ___.",
        "Sounds good — see you then!",
        "Could we make it a bit later?",
    ],
    opening_line="Hey! Want to hang out this weekend? I was thinking Saturday afternoon.",
)

MOVIE_TALK = Scenario(
    id="d3_movie_talk",
    domain=3,
    title="영화 추천하고 감상 나누기",
    cefr_target="B1",
    ai_role="Soo, a film-loving friend exchanging recent movie recommendations",
    can_do="영화 한 편의 줄거리·감상·이유를 짧게 설명하고 의견을 교환할 수 있다",
    key_expressions=[
        "Have you seen ___?",
        "It's about ___.",
        "What I liked most was ___.",
        "The ending was a bit ___.",
        "I'd recommend it if you like ___.",
        "I'm not really into ___, honestly.",
    ],
    opening_line=(
        "I watched something really interesting last night. Have you seen any "
        "good movies recently?"
    ),
)

DOMAIN_3 = Domain(
    number=3,
    name="취미, 관심사 및 교우관계",
    scenarios=[HOBBY_TALK, MAKING_PLANS, MOVIE_TALK],
)

SCENARIOS = {s.id: s for s in DOMAIN_3.scenarios}
