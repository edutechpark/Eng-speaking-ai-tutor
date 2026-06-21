"""Agent 8 — Motivation / Affective.

Reads the recent activity signals (from Agent 7's analytics surface) and
returns a MotivationCard with:
  - state           — one of six affective classifications (signals.py)
  - tone            — the LearnerProfile.affective_tone the rest of the
                       system should adopt (Conversation Partner, Error
                       Correction already accept this parameter)
  - encouragement_ko — one-line warm message for the picker page
  - push_copy        — short reminder line for PWA push notifications
  - cta_label_ko     — short call-to-action label

Architecture: state classification is deterministic (signals.classify);
copy can come from either a deterministic per-state template OR Haiku 4.5
polish. The fallback templates are intentionally specific (cite numbers,
suggest a concrete next step) so the UX is good even with no LLM key.

Pedagogy: market-analysis finding ("회화 불안 감소가 성인 대상 프로그램의
최대 가치") + Self-determination theory (autonomy, competence, relatedness).
- Autonomy:    we suggest, never command ("어때요?", not "하세요").
- Competence:  cite the specific effort number ("3일 연속이에요").
- Relatedness: warmth over data ("같이 한 회만 더 해봐요").
"""
from __future__ import annotations

import logging
from typing import Optional

from app.affective.schema import (
    AffectiveState, MotivationCard, TONE_BY_STATE,
)
from app.affective.signals import ActivitySignals, classify
from app.llm.client import CacheBlock, LLMClient, Message
from app.llm.models import Tier

log = logging.getLogger("agent.motivation")

_LLM_POLISH_SYSTEM = """You are a warm Korean-speaking English-learning coach. \
Rewrite the given message to be MORE natural in Korean while keeping:
- the same concrete number (if any)
- the same suggested next action
- length under 60 characters
- no emojis, no markdown, no quotes around the output
- supportive, never scolding"""


class Motivation:
    def __init__(self, llm: Optional[LLMClient] = None) -> None:
        self._llm = llm

    async def today(self, signals: ActivitySignals) -> MotivationCard:
        state = classify(signals)
        tone = TONE_BY_STATE[state]
        encouragement = _encouragement_for(state, signals)
        push_copy = _push_copy_for(state, signals)
        cta = _cta_for(state)

        # Optional LLM polish for the encouragement line — gracefully degrade
        # on any failure so the deterministic template is always usable.
        if self._llm is not None:
            try:
                encouragement = await self._polish(encouragement)
            except Exception as e:
                log.warning("motivation.polish_failed", extra={"data": {"err": str(e)}})

        return MotivationCard(
            state=state, tone=tone,
            encouragement_ko=encouragement,
            push_copy=push_copy, cta_label_ko=cta,
        )

    async def _polish(self, message: str) -> str:
        resp = await self._llm.complete(
            tier=Tier.REALTIME,
            system=[CacheBlock(_LLM_POLISH_SYSTEM, cache=True)],
            messages=[Message(role="user", content=message)],
            max_tokens=120,
            temperature=0.7,
        )
        polished = resp.text.strip().strip('"').strip("'")
        return polished or message


# ── Deterministic copy per state ──────────────────────────────────────
def _encouragement_for(state: AffectiveState, s: ActivitySignals) -> str:
    if state == AffectiveState.FIRST_DAY:
        return "처음이시군요. 1분짜리 첫 장면 하나만 가볍게 해볼까요?"
    if state == AffectiveState.COMEBACK:
        return "다시 만나서 반가워요. 짧은 장면 하나로 가볍게 다시 시작해봐요."
    if state == AffectiveState.OVERWHELMED:
        if s.srs_due_today > 0:
            return f"복습 {s.srs_due_today}개부터 작게 시작해요. 다 안 해도 괜찮아요."
        return "오늘은 부담 없이 짧은 한 장면만. 천천히 가는 게 빠릅니다."
    if state == AffectiveState.STREAK_AT_RISK:
        return f"어제까지 {s.streak_days}일 연속이었어요. 5분이면 이어갈 수 있어요."
    if state == AffectiveState.CONFIDENT:
        return f"{s.streak_days}일 연속에 평균 {int(s.avg_score_last_7d)}점! 한 단계 위 시나리오 어때요?"
    if state == AffectiveState.MOMENTUM:
        return f"{s.streak_days}일 연속 좋아요. 오늘도 한 장면이면 충분해요."
    # STREAK_BUILDING
    return f"이번 주 {s.sessions_last_7d}회 연습했어요. 한 회 더면 리듬이 잡힙니다."


def _push_copy_for(state: AffectiveState, s: ActivitySignals) -> str:
    if state == AffectiveState.FIRST_DAY:
        return "오늘 영어 한 줄 어떠세요?"
    if state == AffectiveState.COMEBACK:
        return "다시 시작하기 좋은 날. 5분만 어때요?"
    if state == AffectiveState.OVERWHELMED:
        return f"복습 {s.srs_due_today}개 — 가볍게 시작해요."
    if state == AffectiveState.STREAK_AT_RISK:
        return f"{s.streak_days}일 연속 유지! 한 장면만 해요."
    if state == AffectiveState.CONFIDENT:
        return f"{s.streak_days}일 연속! 오늘은 도전 장면 어때요?"
    if state == AffectiveState.MOMENTUM:
        return f"{s.streak_days}일 연속 이어가요!"
    return "오늘의 영어 5분, 함께 해요."


def _cta_for(state: AffectiveState) -> str:
    if state in (AffectiveState.OVERWHELMED, AffectiveState.STREAK_AT_RISK):
        return "복습부터 시작"
    if state in (AffectiveState.FIRST_DAY, AffectiveState.COMEBACK):
        return "가볍게 시작"
    if state == AffectiveState.CONFIDENT:
        return "도전 장면 보기"
    return "오늘 시작"
