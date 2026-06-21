"""Cohort aggregator + survey-event verification.

The CLI itself is a thin shell around ``build_snapshot``; the cohort
projections are pure functions of (events, records, now), so we test those
directly. Time-deterministic via an injected ``now``.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from app.analytics.cohort import (
    avg_confidence, avg_minutes_per_active_day, build_snapshot,
    domain_mastery_rate, retention_curve, unique_active_learners,
)
from app.analytics.schema import EventType, make_event
from app.curriculum.schema import MasteryRecord


NOW = datetime(2026, 6, 20, 9, 0, tzinfo=timezone.utc)


def _ev(event_type=EventType.TURN_COMPLETED, *, learner="u1", days_ago=0, **payload):
    return make_event(learner, event_type,
                      ts=NOW - timedelta(days=days_ago), **payload)


# ── Active learners ───────────────────────────────────────────────────
class ActiveLearnersTest(unittest.TestCase):
    def test_distinct_within_window(self):
        evs = [
            _ev(learner="u1", days_ago=0),
            _ev(learner="u1", days_ago=1),     # same learner, still 1
            _ev(learner="u2", days_ago=2),
            _ev(learner="u3", days_ago=10),    # outside 7d window
        ]
        self.assertEqual(unique_active_learners(evs, 7, now=NOW), 2)
        self.assertEqual(unique_active_learners(evs, 30, now=NOW), 3)

    def test_empty(self):
        self.assertEqual(unique_active_learners([], 7, now=NOW), 0)


# ── Retention ─────────────────────────────────────────────────────────
class RetentionTest(unittest.TestCase):
    def test_d1_retention_counts_only_first_day_cohort_returners(self):
        # Cohort: learners whose FIRST activity was 1 day ago.
        evs = [
            # u1: first day-1, returned day-0  → COUNTED
            _ev(learner="u1", days_ago=1),
            _ev(learner="u1", days_ago=0),
            # u2: first day-1, did NOT return  → in cohort, not returned
            _ev(learner="u2", days_ago=1),
            # u3: first day-5 (older cohort)   → ignored
            _ev(learner="u3", days_ago=5),
            _ev(learner="u3", days_ago=4),
        ]
        r = retention_curve(evs, cohort_age_days=1, measure_day_offset=1, now=NOW)
        self.assertEqual(r.cohort_size, 2)
        self.assertEqual(r.returned, 1)
        self.assertEqual(r.rate, 0.5)

    def test_empty_cohort_returns_zero_rate(self):
        r = retention_curve([], cohort_age_days=7, measure_day_offset=7, now=NOW)
        self.assertEqual((r.cohort_size, r.returned, r.rate), (0, 0, 0.0))


# ── Engagement ────────────────────────────────────────────────────────
class EngagementTest(unittest.TestCase):
    def test_zero_when_no_activity(self):
        self.assertEqual(avg_minutes_per_active_day([], 7, now=NOW), 0.0)

    def test_uses_turn_and_finish_weights(self):
        # 2 turns + 1 finish on a single day = 2*0.5 + 1*1.0 = 2.0 minutes / 1 day = 2.0
        evs = [
            _ev(EventType.TURN_COMPLETED, days_ago=0),
            _ev(EventType.TURN_COMPLETED, days_ago=0),
            _ev(EventType.SESSION_FINISHED, days_ago=0, score_avg=80),
        ]
        self.assertAlmostEqual(avg_minutes_per_active_day(evs, 7, now=NOW), 2.0)

    def test_spreads_over_multiple_active_days(self):
        evs = [
            _ev(EventType.SESSION_FINISHED, days_ago=0, score_avg=80),
            _ev(EventType.SESSION_FINISHED, days_ago=1, score_avg=80),
        ]
        # 2 minutes total / 2 active days = 1.0
        self.assertAlmostEqual(avg_minutes_per_active_day(evs, 7, now=NOW), 1.0)


# ── Domain mastery ────────────────────────────────────────────────────
class DomainMasteryRateTest(unittest.TestCase):
    def test_rate_per_domain(self):
        rs = [
            MasteryRecord("d1_first_meeting", "A1", 90, True),
            MasteryRecord("d1_daily_routine", "A1", 50, False),
            MasteryRecord("d4_hotel_checkin", "A2", 80, True),
        ]
        rates = domain_mastery_rate(rs)
        self.assertAlmostEqual(rates[1], 0.5)        # 1 of 2 mastered
        self.assertAlmostEqual(rates[4], 1.0)        # 1 of 1 mastered
        self.assertEqual(rates[3], 0.0)              # no attempts -> 0.0

    def test_unknown_scenario_ignored(self):
        rs = [MasteryRecord("d9_fake", "A1", 99, True)]
        rates = domain_mastery_rate(rs)
        # Should not blow up, and unknown id contributes to nothing.
        self.assertTrue(all(v == 0.0 for v in rates.values()))


# ── Confidence (survey) ───────────────────────────────────────────────
class ConfidenceTest(unittest.TestCase):
    def test_mean_of_window(self):
        evs = [
            _ev(EventType.AFFECTIVE_SURVEY, days_ago=1, confidence=4),
            _ev(EventType.AFFECTIVE_SURVEY, days_ago=2, confidence=2),
            _ev(EventType.AFFECTIVE_SURVEY, days_ago=10, confidence=5),  # outside 7d
        ]
        mean, n = avg_confidence(evs, 7, now=NOW)
        self.assertAlmostEqual(mean, 3.0)
        self.assertEqual(n, 2)

    def test_no_responses_yields_zero_and_n_zero(self):
        mean, n = avg_confidence([], 7, now=NOW)
        self.assertEqual((mean, n), (0.0, 0))

    def test_out_of_range_confidence_ignored(self):
        evs = [
            _ev(EventType.AFFECTIVE_SURVEY, days_ago=0, confidence=99),  # invalid
            _ev(EventType.AFFECTIVE_SURVEY, days_ago=0, confidence=4),
        ]
        mean, n = avg_confidence(evs, 7, now=NOW)
        self.assertEqual(n, 1)
        self.assertAlmostEqual(mean, 4.0)


# ── Snapshot composition ──────────────────────────────────────────────
class SnapshotTest(unittest.TestCase):
    def test_to_dict_has_expected_top_level_keys(self):
        snap = build_snapshot(events=[], records=[], now=NOW)
        d = snap.to_dict()
        for key in (
            "generated_at_iso", "active_learners", "minutes_per_active_day_7d",
            "domain_mastery_rate", "confidence_7d", "confidence_30d", "retention",
        ):
            self.assertIn(key, d)
        # Retention block always has d1/d7/d30 (zero rates for empty cohort).
        self.assertEqual(set(d["retention"].keys()), {"d1", "d7", "d30"})


# ── iter_all on the stores (lightweight smoke) ────────────────────────
class IterAllTest(unittest.TestCase):
    def test_in_memory_analytics_iter_all_across_learners(self):
        from app.analytics.store import InMemoryAnalyticsStore
        store = InMemoryAnalyticsStore()
        store.append(_ev(learner="u1"))
        store.append(_ev(learner="u2"))
        store.append(_ev(learner="u1", days_ago=1))
        self.assertEqual(len(store.iter_all()), 3)

    def test_in_memory_mastery_iter_all(self):
        from app.curriculum.store import InMemoryMasteryStore
        store = InMemoryMasteryStore()
        store.record("u1", MasteryRecord("d1_first_meeting", "A1", 80, True))
        store.record("u2", MasteryRecord("d4_hotel_checkin", "A2", 70, False))
        self.assertEqual(len(store.iter_all()), 2)


if __name__ == "__main__":
    unittest.main()
