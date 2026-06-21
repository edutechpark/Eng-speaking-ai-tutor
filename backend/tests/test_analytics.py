"""Stdlib-only verification of Agent 7 (Learning Analytics).

Covers:
  Aggregator (pure) — streak (today / yesterday fairness), 7-day windows,
    avg score, weak-area frequency ranking, domain mastery rollup.
  Store — append + per-learner isolation + since/event_type filters.
  Agent — deterministic fallback insight (no LLM) AND LLM-generated insight
    (FakeLLM), composition combines event log + mastery store + SRS agent.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from app.agents.analytics import LearningAnalytics
from app.agents.srs import SrsAgent
from app.analytics.aggregator import (
    avg_score_last_n_days, mastery_by_domain, minutes_last_n_days,
    sessions_last_n_days, streak_days, weak_areas,
)
from app.analytics.schema import EventType, make_event
from app.analytics.store import InMemoryAnalyticsStore
from app.curriculum.schema import MasteryRecord
from app.curriculum.store import InMemoryMasteryStore
from app.llm.client import LLMResponse
from app.srs.store import InMemorySrsStore


NOW = datetime(2026, 6, 7, 15, 0, tzinfo=timezone.utc)


def _ev(event_type, *, days_ago=0, **payload):
    return make_event(
        "u1", event_type, ts=NOW - timedelta(days=days_ago), **payload,
    )


class AggregatorTest(unittest.TestCase):
    def test_streak_counts_consecutive_days_including_today(self):
        evs = [
            _ev(EventType.TURN_COMPLETED, days_ago=0),
            _ev(EventType.TURN_COMPLETED, days_ago=1),
            _ev(EventType.TURN_COMPLETED, days_ago=2),
        ]
        self.assertEqual(streak_days(evs, now=NOW), 3)

    def test_streak_fair_when_today_missed(self):
        # No activity today; learner WAS active yesterday and the two days before.
        # Streak should NOT collapse to 0 — show the recent effort.
        evs = [
            _ev(EventType.TURN_COMPLETED, days_ago=1),
            _ev(EventType.TURN_COMPLETED, days_ago=2),
            _ev(EventType.TURN_COMPLETED, days_ago=3),
        ]
        self.assertEqual(streak_days(evs, now=NOW), 3)

    def test_streak_breaks_on_gap(self):
        evs = [
            _ev(EventType.TURN_COMPLETED, days_ago=0),
            _ev(EventType.TURN_COMPLETED, days_ago=1),
            _ev(EventType.TURN_COMPLETED, days_ago=4),   # gap on day 2 and 3
        ]
        self.assertEqual(streak_days(evs, now=NOW), 2)

    def test_streak_zero_when_no_events(self):
        self.assertEqual(streak_days([], now=NOW), 0)

    def test_sessions_and_minutes_7d_window(self):
        evs = [
            _ev(EventType.SESSION_FINISHED, days_ago=2, score_avg=80),
            _ev(EventType.SESSION_FINISHED, days_ago=6, score_avg=60),
            _ev(EventType.SESSION_FINISHED, days_ago=9, score_avg=20),  # outside window
            _ev(EventType.TURN_COMPLETED, days_ago=1),
            _ev(EventType.TURN_COMPLETED, days_ago=1),
        ]
        self.assertEqual(sessions_last_n_days(evs, 7, now=NOW), 2)
        # 2 finishes + 2 turns -> 2*1.0 + 2*0.5 = 3.0 minutes
        self.assertAlmostEqual(minutes_last_n_days(evs, 7, now=NOW), 3.0)

    def test_avg_score_ignores_outside_window_and_non_finish(self):
        evs = [
            _ev(EventType.SESSION_FINISHED, days_ago=1, score_avg=80),
            _ev(EventType.SESSION_FINISHED, days_ago=3, score_avg=60),
            _ev(EventType.SESSION_FINISHED, days_ago=9, score_avg=10),
            _ev(EventType.SRS_REVIEW, days_ago=1, rating="good"),
        ]
        self.assertAlmostEqual(avg_score_last_n_days(evs, 7, now=NOW), 70.0)

    def test_avg_score_zero_when_no_data(self):
        self.assertEqual(avg_score_last_n_days([], 7, now=NOW), 0.0)

    def test_weak_areas_ranks_by_frequency(self):
        evs = [
            _ev(EventType.SESSION_FINISHED, days_ago=1,
                missing=["과거시제 일관성", "관사 정확도"]),
            _ev(EventType.SESSION_FINISHED, days_ago=2,
                missing=["과거시제 일관성"]),
            _ev(EventType.SESSION_FINISHED, days_ago=3,
                missing=["발음 보완"]),
        ]
        ranked = weak_areas(evs, now=NOW, top=2)
        self.assertEqual(ranked[0], "과거시제 일관성")
        self.assertEqual(len(ranked), 2)

    def test_mastery_by_domain_rollup(self):
        records = [
            MasteryRecord("d1_first_meeting", "A1", 90.0, True),
            MasteryRecord("d1_daily_routine", "A1", 60.0, False),
            MasteryRecord("d4_hotel_checkin", "A2", 80.0, True),
        ]
        rows = mastery_by_domain(records)
        by_num = {r.number: r for r in rows}
        self.assertEqual(by_num[1].attempted, 2)
        self.assertEqual(by_num[1].mastered, 1)
        self.assertGreater(by_num[1].total, 0)
        self.assertEqual(by_num[4].mastered, 1)
        # Untouched domain shows zeros, not missing.
        self.assertEqual(by_num[3].attempted, 0)


class StoreTest(unittest.TestCase):
    def test_isolation_and_filters(self):
        store = InMemoryAnalyticsStore()
        store.append(_ev(EventType.TURN_COMPLETED, days_ago=1))
        store.append(_ev(EventType.SESSION_FINISHED, days_ago=2, score_avg=70))
        store.append(make_event("u2", EventType.TURN_COMPLETED, ts=NOW))
        u1 = store.list("u1")
        self.assertEqual(len(u1), 2)
        self.assertEqual(len(store.list("u2")), 1)
        # since filter
        recent = store.list("u1", since=NOW - timedelta(days=1, hours=1))
        self.assertEqual(len(recent), 1)
        # event_type filter
        finishes = store.list("u1", event_type=EventType.SESSION_FINISHED)
        self.assertEqual(len(finishes), 1)


class AgentTest(unittest.IsolatedAsyncioTestCase):
    async def test_fallback_insight_when_no_llm(self):
        events = InMemoryAnalyticsStore()
        events.append(_ev(EventType.SESSION_FINISHED, days_ago=0, score_avg=75))
        events.append(_ev(EventType.SESSION_FINISHED, days_ago=1, score_avg=70))
        events.append(_ev(EventType.SESSION_FINISHED, days_ago=2, score_avg=68))
        mastery = InMemoryMasteryStore()
        mastery.record("u1", MasteryRecord("d1_first_meeting", "A1", 80, True))
        srs = SrsAgent(InMemorySrsStore())  # no LLM, no due items
        agent = LearningAnalytics(events, mastery, srs, llm=None)

        snap = await agent.dashboard("u1", "A2", now=NOW)
        self.assertEqual(snap.cefr_overall, "A2")
        self.assertEqual(snap.streak_days, 3)
        self.assertEqual(snap.sessions_last_7d, 3)
        self.assertGreater(snap.avg_score_last_7d, 0)
        self.assertTrue(snap.insight_ko, "fallback insight must always be non-empty")
        # At least one mastered scenario surfaces in the domain rollup.
        d1 = next(d for d in snap.mastery_by_domain if d.number == 1)
        self.assertEqual(d1.mastered, 1)

    async def test_empty_state_returns_warm_first_step_insight(self):
        agent = LearningAnalytics(
            InMemoryAnalyticsStore(), InMemoryMasteryStore(),
            SrsAgent(InMemorySrsStore()), llm=None,
        )
        snap = await agent.dashboard("u1", "A1", now=NOW)
        self.assertEqual(snap.streak_days, 0)
        self.assertEqual(snap.sessions_last_7d, 0)
        # Insight nudges first step instead of guilt-tripping.
        self.assertIn("시작", snap.insight_ko)

    async def test_llm_insight_used_when_available(self):
        class FakeLLM:
            async def complete(self, **_):
                return LLMResponse(text='"3일 연속 좋았어요. 오늘 한 장면만 더!"', model="fake")
        events = InMemoryAnalyticsStore()
        events.append(_ev(EventType.SESSION_FINISHED, days_ago=0, score_avg=80))
        agent = LearningAnalytics(
            events, InMemoryMasteryStore(),
            SrsAgent(InMemorySrsStore()), llm=FakeLLM(),
        )
        snap = await agent.dashboard("u1", "A1", now=NOW)
        # Surrounding quotes stripped, LLM text used verbatim.
        self.assertEqual(snap.insight_ko, "3일 연속 좋았어요. 오늘 한 장면만 더!")

    async def test_llm_failure_falls_back_silently(self):
        class BoomLLM:
            async def complete(self, **_):
                raise RuntimeError("provider down")
        agent = LearningAnalytics(
            InMemoryAnalyticsStore(), InMemoryMasteryStore(),
            SrsAgent(InMemorySrsStore()), llm=BoomLLM(),
        )
        snap = await agent.dashboard("u1", "A1", now=NOW)
        self.assertTrue(snap.insight_ko, "fallback must trigger on LLM failure")


if __name__ == "__main__":
    unittest.main()
