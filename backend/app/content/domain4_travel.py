"""Domain ④ — 여행 또는 상황 중심 대화 (travel / situation-centered).

Pedagogy focus per DEVELOPMENT_PLAN §4: 요청/불평 · 전치사 · 수량 · 문제해결
화행. Goal: "체크인·주문·문제상황을 해결할 수 있다" — the most directly
transferable domain for adult learners traveling abroad on short notice.
"""
from __future__ import annotations

from app.content.schema import Domain, Scenario

HOTEL_CHECKIN = Scenario(
    id="d4_hotel_checkin",
    domain=4,
    title="호텔 체크인 — 예약 확인·요청사항",
    cefr_target="A2",
    ai_role="Maya, the front-desk agent at a mid-range city hotel",
    can_do="예약을 확인하고 객실 요청(고층·금연 등)을 정중하게 전달할 수 있다",
    key_expressions=[
        "I have a reservation under ___.",
        "I'd like to check in, please.",
        "Could I have a room on a higher floor?",
        "Is breakfast included?",
        "What time is check-out?",
        "Could I leave my luggage until then?",
    ],
    opening_line=(
        "Good evening, welcome! Are you checking in tonight? Could I get your name, please?"
    ),
)

RESTAURANT_ORDER = Scenario(
    id="d4_restaurant_order",
    domain=4,
    title="식당 주문 — 잘못 나온 메뉴 정중히 정정하기",
    cefr_target="A2",
    ai_role="Tom, a friendly server who has just brought the wrong dish",
    can_do="잘못된 주문을 부드럽게 지적하고 올바른 메뉴로 교체를 요청할 수 있다",
    key_expressions=[
        "Excuse me, I think there's been a mistake.",
        "I ordered the ___, not the ___.",
        "Could you bring me ___ instead?",
        "No worries, thanks for fixing it.",
        "Could we get the check, please?",
        "Is service charge included?",
    ],
    opening_line=(
        "Here's your pasta — one carbonara, hot and ready. Enjoy! Can I get you anything else?"
    ),
)

AIRPORT_DELAY = Scenario(
    id="d4_airport_delay",
    domain=4,
    title="공항 — 항공편 결항·재예약 협상",
    cefr_target="B1",
    ai_role="Sarah, an airline gate agent helping with a cancelled connecting flight",
    can_do="결항 상황을 설명받고 대안 항공편·바우처·숙소를 협상해 해결책을 얻을 수 있다",
    key_expressions=[
        "I just heard my flight was cancelled — what are my options?",
        "Is there an earlier flight available?",
        "Could you put me on the next one to ___?",
        "Will the airline cover a hotel for tonight?",
        "I have a connecting flight at ___ — will I still make it?",
        "Could I get that in writing, please?",
    ],
    opening_line=(
        "I'm really sorry — your flight has been cancelled due to weather. "
        "Let me see what we can do for you. Where are you trying to go?"
    ),
)

DOMAIN_4 = Domain(
    number=4,
    name="여행 및 상황 중심 대화",
    scenarios=[HOTEL_CHECKIN, RESTAURANT_ORDER, AIRPORT_DELAY],
)

SCENARIOS = {s.id: s for s in DOMAIN_4.scenarios}
