"""Storage layer verification — 5 stores × 2 backends.

For each store we share one contract mixin and run it against both backends:
  - InMemory*Store (always — stdlib only)
  - SQLAlchemy*Store backed by SQLite in-memory (skipped when SQLAlchemy
    isn't installed)

The shared mixins are the spec: any future backend (Postgres CI fixture,
Redis cache layer, etc.) plugs in by adding one more `TestCase` subclass.
"""
from __future__ import annotations

import datetime as dt
import unittest

from app.analytics.schema import EventType, make_event
from app.analytics.store import InMemoryAnalyticsStore
from app.curriculum.schema import MasteryRecord
from app.curriculum.store import InMemoryMasteryStore
from app.diagnostic.schema import ProbeResponse
from app.diagnostic.store import InMemoryPlacementStore
from app.push.schema import PushSubscription
from app.push.store import InMemoryPushStore
from app.srs.schema import SrsItem
from app.srs.store import InMemorySrsStore


# ── SQLAlchemy helper used by all SQLAlchemy contract classes ─────────
def _make_sql_store(maker_name: str):
    """Import the factory lazily; skip the whole test if SQLAlchemy absent."""
    try:
        from app.storage.engine import reset_for_tests
        from app.storage import factory
    except ImportError as e:
        raise unittest.SkipTest(f"SQLAlchemy not installed: {e}")
    reset_for_tests()
    return getattr(factory, maker_name)("sqlite", "sqlite:///:memory:"), reset_for_tests


# ══ MasteryStore ══════════════════════════════════════════════════════
class _MasteryStoreContract:
    def _rec(self, scenario_id="d1_first_meeting", mastered=True, score=85.0,
             cefr="A1"):
        return MasteryRecord(
            scenario_id=scenario_id, cefr=cefr, score_avg=score,
            mastered=mastered,
            last_judged_iso=dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc).isoformat(),
        )

    def test_record_then_list_round_trips_fields(self):
        self.store.record("u1", self._rec(score=88, mastered=True))
        rows = self.store.list("u1")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].scenario_id, "d1_first_meeting")
        self.assertEqual(rows[0].score_avg, 88.0)
        self.assertTrue(rows[0].mastered)
        self.assertTrue(rows[0].last_judged_iso)

    def test_re_recording_same_scenario_updates_in_place(self):
        self.store.record("u1", self._rec(score=50, mastered=False))
        self.store.record("u1", self._rec(score=92, mastered=True))
        rows = self.store.list("u1")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].score_avg, 92.0)
        self.assertTrue(rows[0].mastered)

    def test_per_learner_isolation(self):
        self.store.record("u1", self._rec(scenario_id="d1_first_meeting"))
        self.store.record("u2", self._rec(scenario_id="d2_office_hours"))
        self.assertEqual(len(self.store.list("u1")), 1)
        self.assertEqual(len(self.store.list("u2")), 1)
        self.assertEqual(self.store.list("u3"), [])

    def test_completed_scenario_ids_distinct(self):
        self.store.record("u1", self._rec(scenario_id="d1_first_meeting"))
        self.store.record("u1", self._rec(scenario_id="d4_hotel_checkin"))
        self.store.record("u1", self._rec(scenario_id="d1_first_meeting", score=99))
        self.assertEqual(sorted(self.store.completed_scenario_ids("u1")),
                         ["d1_first_meeting", "d4_hotel_checkin"])


class InMemoryMasteryContractTest(unittest.TestCase, _MasteryStoreContract):
    def setUp(self):
        self.store = InMemoryMasteryStore()


class SQLAlchemyMasteryContractTest(unittest.TestCase, _MasteryStoreContract):
    def setUp(self):
        self.store, self._reset = _make_sql_store("make_mastery_store")

    def tearDown(self):
        self._reset()


# ══ PushStore ═════════════════════════════════════════════════════════
def _sub(learner="u1", endpoint="https://push.example/a"):
    return PushSubscription(learner, endpoint, "p", "a", "ua")


class _PushStoreContract:
    def test_upsert_dedups_on_endpoint(self):
        self.store.upsert(_sub("u1", "e1"))
        self.store.upsert(_sub("u1", "e1"))            # same endpoint -> dedup
        self.store.upsert(_sub("u1", "e2"))
        self.assertEqual(len(self.store.list_for("u1")), 2)

    def test_per_learner_isolation_and_all(self):
        self.store.upsert(_sub("u1", "e1"))
        self.store.upsert(_sub("u2", "e2"))
        self.assertEqual(len(self.store.list_for("u1")), 1)
        self.assertEqual(len(self.store.list_for("u2")), 1)
        self.assertEqual(len(self.store.all_subscriptions()), 2)

    def test_remove_returns_true_then_false(self):
        self.store.upsert(_sub("u1", "e1"))
        self.assertTrue(self.store.remove("u1", "e1"))
        self.assertFalse(self.store.remove("u1", "e1"))


class InMemoryPushContractTest(unittest.TestCase, _PushStoreContract):
    def setUp(self):
        self.store = InMemoryPushStore()


class SQLAlchemyPushContractTest(unittest.TestCase, _PushStoreContract):
    def setUp(self):
        self.store, self._reset = _make_sql_store("make_push_store")

    def tearDown(self):
        self._reset()


# ══ PlacementStore ════════════════════════════════════════════════════
class _PlacementStoreContract:
    def test_create_returns_unique_session_id(self):
        a = self.store.create()
        b = self.store.create()
        self.assertNotEqual(a.id, b.id)
        self.assertFalse(a.finalized)
        self.assertEqual(a.responses, [])

    def test_add_response_then_get_preserves_order(self):
        s = self.store.create()
        self.store.add_response(s.id, ProbeResponse("p1_intro", "Hi Jisoo"))
        self.store.add_response(s.id, ProbeResponse("p2_routine", "Coffee then work"))
        loaded = self.store.get(s.id)
        ids = [r.probe_id for r in loaded.responses]
        self.assertEqual(ids, ["p1_intro", "p2_routine"])

    def test_re_answering_same_probe_replaces(self):
        s = self.store.create()
        self.store.add_response(s.id, ProbeResponse("p1_intro", "first"))
        self.store.add_response(s.id, ProbeResponse("p1_intro", "second"))
        loaded = self.store.get(s.id)
        self.assertEqual(len(loaded.responses), 1)
        self.assertEqual(loaded.responses[0].text, "second")

    def test_finalize_blocks_further_responses(self):
        s = self.store.create()
        self.store.finalize(s.id)
        with self.assertRaises(ValueError):
            self.store.add_response(s.id, ProbeResponse("p1_intro", "late"))


class InMemoryPlacementContractTest(unittest.TestCase, _PlacementStoreContract):
    def setUp(self):
        self.store = InMemoryPlacementStore()


class SQLAlchemyPlacementContractTest(unittest.TestCase, _PlacementStoreContract):
    def setUp(self):
        self.store, self._reset = _make_sql_store("make_placement_store")

    def tearDown(self):
        self._reset()


# ══ SrsStore ══════════════════════════════════════════════════════════
_T0 = dt.datetime(2026, 6, 8, 9, 0, tzinfo=dt.timezone.utc)


def _srs(expression="Nice to meet you.", learner="u1", *, due_at=None):
    return SrsItem(
        learner_id=learner, expression=expression,
        scenario_id_origin="d1_first_meeting",
        stability=1.0, difficulty=0.3, reps=0,
        due_at=due_at or _T0 + dt.timedelta(days=1),
        created_at=_T0, last_reviewed_at=None,
    )


class _SrsStoreContract:
    def test_upsert_then_get(self):
        self.store.upsert(_srs())
        got = self.store.get("u1", "Nice to meet you.")
        self.assertIsNotNone(got)
        self.assertEqual(got.expression, "Nice to meet you.")
        self.assertEqual(got.reps, 0)

    def test_upsert_replaces_in_place(self):
        self.store.upsert(_srs())
        updated = _srs()
        updated.reps = 3
        updated.stability = 7.5
        self.store.upsert(updated)
        rows = self.store.list("u1")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].reps, 3)

    def test_due_filters_by_time_and_orders_most_overdue_first(self):
        self.store.upsert(_srs("a", due_at=_T0 + dt.timedelta(days=1)))
        self.store.upsert(_srs("b", due_at=_T0 - dt.timedelta(days=5)))
        # At T0: only "b" (overdue 5 days) is due.
        due_now = self.store.due("u1", _T0)
        self.assertEqual([i.expression for i in due_now], ["b"])
        # At T0+2d: both due, most-overdue first.
        due_later = self.store.due("u1", _T0 + dt.timedelta(days=2))
        self.assertEqual([i.expression for i in due_later], ["b", "a"])

    def test_count_due(self):
        self.store.upsert(_srs("a", due_at=_T0 - dt.timedelta(days=1)))
        self.store.upsert(_srs("b", due_at=_T0 - dt.timedelta(days=1)))
        self.store.upsert(_srs("c", due_at=_T0 + dt.timedelta(days=1)))
        self.assertEqual(self.store.count_due("u1", _T0), 2)


class InMemorySrsContractTest(unittest.TestCase, _SrsStoreContract):
    def setUp(self):
        self.store = InMemorySrsStore()


class SQLAlchemySrsContractTest(unittest.TestCase, _SrsStoreContract):
    def setUp(self):
        self.store, self._reset = _make_sql_store("make_srs_store")

    def tearDown(self):
        self._reset()


# ══ AnalyticsStore ════════════════════════════════════════════════════
def _ev(event_type=EventType.TURN_COMPLETED, *, learner="u1", days_ago=0, **payload):
    return make_event(learner, event_type,
                      ts=_T0 - dt.timedelta(days=days_ago), **payload)


class _AnalyticsStoreContract:
    def test_append_and_list_round_trips(self):
        self.store.append(_ev(scenario_id="d1_first_meeting"))
        evs = self.store.list("u1")
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0].learner_id, "u1")
        self.assertEqual(evs[0].event_type, EventType.TURN_COMPLETED)
        self.assertEqual(evs[0].payload.get("scenario_id"), "d1_first_meeting")

    def test_since_filter_excludes_older_events(self):
        self.store.append(_ev(days_ago=10))
        self.store.append(_ev(days_ago=1))
        recent = self.store.list("u1", since=_T0 - dt.timedelta(days=5))
        self.assertEqual(len(recent), 1)

    def test_event_type_filter(self):
        self.store.append(_ev(EventType.TURN_COMPLETED))
        self.store.append(_ev(EventType.SESSION_FINISHED, score_avg=70))
        finishes = self.store.list("u1", event_type=EventType.SESSION_FINISHED)
        self.assertEqual(len(finishes), 1)
        self.assertEqual(finishes[0].event_type, EventType.SESSION_FINISHED)

    def test_per_learner_isolation(self):
        self.store.append(_ev(learner="u1"))
        self.store.append(_ev(learner="u2"))
        self.assertEqual(len(self.store.list("u1")), 1)
        self.assertEqual(len(self.store.list("u2")), 1)


class InMemoryAnalyticsContractTest(unittest.TestCase, _AnalyticsStoreContract):
    def setUp(self):
        self.store = InMemoryAnalyticsStore()


class SQLAlchemyAnalyticsContractTest(unittest.TestCase, _AnalyticsStoreContract):
    def setUp(self):
        self.store, self._reset = _make_sql_store("make_analytics_store")

    def tearDown(self):
        self._reset()


# ── Backend selector wiring ───────────────────────────────────────────
class FactoryRoutingTest(unittest.TestCase):
    def test_memory_backend_returns_in_memory_store(self):
        try:
            from app.storage.factory import make_mastery_store
        except ImportError as e:
            self.skipTest(f"SQLAlchemy not installed: {e}")
        self.assertIsInstance(
            make_mastery_store("memory", ""), InMemoryMasteryStore,
        )

    def test_unknown_backend_raises_at_init(self):
        try:
            from app.storage.engine import get_engine
        except ImportError as e:
            self.skipTest(f"SQLAlchemy not installed: {e}")
        with self.assertRaises(ValueError):
            get_engine("snowflake", "anything://x")


if __name__ == "__main__":
    unittest.main()
