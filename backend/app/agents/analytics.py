"""Agent 7 — Learning Analytics.

Pure aggregation (deterministic) + ONE short Korean narrative sentence (LLM,
Sonnet 4.6) — the insight makes the numbers feel like progress instead of
noise. Pedagogy: highlight EFFORT and ONE concrete next step, not a long
diagnostic ("성취 강조 우선, 약점은 다음 1가지만 제안" — AGENTS.md §Agent 7).

Source of truth split:
  * activity counts / streak / minutes / avg score / weak areas
      <- AnalyticsStore (event log)
  * domain mastery progress
      <- MasteryStore (Agent 10's verdicts)
  * SRS pressure (due today)
      <- SrsStore (Agent 6)
  * learner CEFR
      <- LearnerProfile (Diagnostic / Agent 2)
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from app.agents.srs import SrsAgent
from app.analytics.aggregator import (
    avg_score_last_n_days, mastery_by_domain, minutes_last_n_days,
    sessions_last_n_days, streak_days, weak_areas,
)
from app.analytics.schema import DashboardSnapshot
from app.analytics.store import AnalyticsStore
from app.curriculum.store import MasteryStore
from app.llm.client import CacheBlock, LLMClient, Message
from app.llm.models import Tier

log = logging.getLogger("agent.analytics")

_INSIGHT_SYSTEM = """You are a warm English-learning coach writing ONE \
encouraging Korean sentence (max 50 chars) summarizing this week's progress.

Rules:
- Reference ONE concrete number AND ONE specific next step.
- Start with the positive (effort, streak, growth). Never scold.
- No emojis. No markdown. No quotes around the sentence."""


class LearningAnalytics:
    """Composes a DashboardSnapshot. ``llm`` is optional — without it the
    insight falls back to a deterministic template."""

    def __init__(
        self,
        analytics_store: AnalyticsStore,
        mastery_store: MasteryStore,
        srs_agent: SrsAgent,
        llm: Optional[LLMClient] = None,
    ) -> None:
        self._analytics = analytics_store
        self._mastery = mastery_store
        self._srs = srs_agent
        self._llm = llm

    async def dashboard(
        self,
        learner_id: str,
        learner_cefr: str,
        *,
        now: Optional[datetime] = None,
    ) -> DashboardSnapshot:
        n = now or datetime.now(timezone.utc)
        events = self._analytics.list(learner_id)
        records = self._mastery.list(learner_id)

        snapshot = DashboardSnapshot(
            cefr_overall=learner_cefr,
            streak_days=streak_days(events, now=n),
            sessions_last_7d=sessions_last_n_days(events, 7, now=n),
            minutes_last_7d=minutes_last_n_days(events, 7, now=n),
            avg_score_last_7d=avg_score_last_n_days(events, 7, now=n),
            srs_due_today=self._srs.count_due(learner_id, now=n),
            weak_areas=weak_areas(events, now=n),
            mastery_by_domain=mastery_by_domain(records),
            insight_ko="",                # filled below
        )
        snapshot.insight_ko = await self._insight(snapshot)
        return snapshot

    async def _insight(self, s: DashboardSnapshot) -> str:
        fallback = self._fallback_insight(s)
        if self._llm is None:
            return fallback
        import json
        try:
            resp = await self._llm.complete(
                tier=Tier.BALANCED,
                system=[CacheBlock(_INSIGHT_SYSTEM, cache=True)],
                messages=[Message(role="user", content=json.dumps({
                    "streak_days": s.streak_days,
                    "sessions_last_7d": s.sessions_last_7d,
                    "minutes_last_7d": s.minutes_last_7d,
                    "avg_score_last_7d": s.avg_score_last_7d,
                    "srs_due_today": s.srs_due_today,
                    "weak_areas": s.weak_areas,
                    "cefr_overall": s.cefr_overall,
                }, ensure_ascii=False))],
                max_tokens=120,
                temperature=0.6,
            )
            text = resp.text.strip().strip('"').strip("'")
            return text or fallback
        except Exception:
            return fallback

    @staticmethod
    def _fallback_insight(s: DashboardSnapshot) -> str:
        if s.sessions_last_7d == 0 and s.streak_days == 0:
            return "오늘 한 장면만 짧게 시작해 볼까요?"
        if s.srs_due_today >= 5:
            return f"{s.streak_days}일 연속이에요! 복습 {s.srs_due_today}개부터 가볍게 시작해요."
        if s.streak_days >= 3:
            return f"{s.streak_days}일 연속 학습 중! 오늘도 한 장면만 더 해봐요."
        return f"이번 주 {s.sessions_last_7d}회 연습했어요. 한 회 더면 리듬이 잡힙니다."
