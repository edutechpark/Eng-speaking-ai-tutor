"""Stdlib-only verification of Agent 6 (Spaced Repetition).

Covers:
  Scheduler — initial state, AGAIN collapse, GOOD growth, EASY acceleration,
              difficulty drift, bounds (MIN/MAX stability), now-determinism.
  Store     — per-learner isolation, upsert idempotency, due filtering by
              timestamp, count_due, due ordering (most-overdue first).
  Agent     — enqueue_used idempotency (re-use does NOT reset schedule),
              record_review unknown-key error, due_items returns context
              variations, count_due passthrough.
  Integration — Curriculum.G3 input (count_due) updates as turns enqueue items.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from app.agents.srs import SrsAgent
from app.srs.scheduler import (
    INITIAL_DIFFICULTY, INITIAL_STABILITY_DAYS, MAX_STABILITY_DAYS,
    MIN_STABILITY_DAYS, apply_review, init_from_use,
)
from app.srs.schema import Rating, SrsItem
from app.srs.store import InMemorySrsStore


T0 = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)


def _new(now=T0, expr="Nice to meet you.") -> SrsItem:
    return init_from_use(
        learner_id="u1", expression=expr, scenario_id_origin="d1_first_meeting", now=now,
    )


class SchedulerTest(unittest.TestCase):
    def test_init_from_use_defaults(self):
        item = _new()
        self.assertEqual(item.stability, INITIAL_STABILITY_DAYS)
        self.assertEqual(item.difficulty, INITIAL_DIFFICULTY)
        self.assertEqual(item.reps, 0)
        # First review is tomorrow.
        self.assertEqual(item.due_at, T0 + timedelta(days=INITIAL_STABILITY_DAYS))
        self.assertIsNone(item.last_reviewed_at)

    def test_good_grows_stability(self):
        item = _new()
        for _ in range(3):
            item = apply_review(item, Rating.GOOD, T0)
        # Stability grew (curve expansion = consolidation).
        self.assertGreater(item.stability, INITIAL_STABILITY_DAYS)
        self.assertEqual(item.reps, 3)
        self.assertEqual(item.due_at, T0 + timedelta(days=item.stability))

    def test_easy_grows_faster_than_good(self):
        good = apply_review(_new(), Rating.GOOD, T0)
        easy = apply_review(_new(), Rating.EASY, T0)
        self.assertGreater(easy.stability, good.stability)

    def test_again_collapses_stability(self):
        # Build up stability with GOOD, then fail with AGAIN.
        item = _new()
        for _ in range(4):
            item = apply_review(item, Rating.GOOD, T0)
        before = item.stability
        item = apply_review(item, Rating.AGAIN, T0)
        self.assertLess(item.stability, before)
        # AGAIN also pushes difficulty up.
        self.assertGreater(item.difficulty, INITIAL_DIFFICULTY)

    def test_stability_bounds(self):
        # Many EASY in a row hit MAX_STABILITY ceiling.
        item = _new()
        for _ in range(20):
            item = apply_review(item, Rating.EASY, T0)
        self.assertLessEqual(item.stability, MAX_STABILITY_DAYS)
        # Many AGAIN in a row never go below MIN_STABILITY.
        item = _new()
        for _ in range(10):
            item = apply_review(item, Rating.AGAIN, T0)
        self.assertGreaterEqual(item.stability, MIN_STABILITY_DAYS)

    def test_difficulty_clamped_0_to_1(self):
        item = _new()
        for _ in range(30):
            item = apply_review(item, Rating.AGAIN, T0)
        self.assertLessEqual(item.difficulty, 1.0)
        item = _new()
        for _ in range(30):
            item = apply_review(item, Rating.EASY, T0)
        self.assertGreaterEqual(item.difficulty, 0.0)


class StoreTest(unittest.TestCase):
    def test_per_learner_isolation(self):
        store = InMemorySrsStore()
        store.upsert(init_from_use(
            learner_id="u1", expression="hi", scenario_id_origin="x", now=T0))
        store.upsert(init_from_use(
            learner_id="u2", expression="hello", scenario_id_origin="x", now=T0))
        self.assertEqual(len(store.list("u1")), 1)
        self.assertEqual(len(store.list("u2")), 1)
        self.assertIsNone(store.get("u1", "hello"))

    def test_due_filter_by_time(self):
        store = InMemorySrsStore()
        store.upsert(_new(now=T0, expr="a"))           # due T0+1d
        store.upsert(_new(now=T0 - timedelta(days=5), expr="b"))  # due T0-4d (overdue)
        # Query at T0 — only the overdue one ("b") should be due.
        due = store.due("u1", T0)
        self.assertEqual([i.expression for i in due], ["b"])
        # At T0+2d both are due, most-overdue first.
        due = store.due("u1", T0 + timedelta(days=2))
        self.assertEqual([i.expression for i in due], ["b", "a"])
        self.assertEqual(store.count_due("u1", T0 + timedelta(days=2)), 2)

    def test_upsert_replaces_in_place(self):
        store = InMemorySrsStore()
        store.upsert(_new(now=T0, expr="hi"))
        # Reviewing replaces the same row, not appends.
        item = store.get("u1", "hi")
        updated = apply_review(item, Rating.GOOD, T0)
        store.upsert(updated)
        self.assertEqual(len(store.list("u1")), 1)
        self.assertEqual(store.get("u1", "hi").reps, 1)


class AgentTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = InMemorySrsStore()
        # No LLM -> deterministic stub variations (test reliability).
        self.agent = SrsAgent(self.store, llm=None)

    def test_enqueue_used_is_idempotent_for_existing_items(self):
        created = self.agent.enqueue_used(
            "u1", ["Nice to meet you.", "What's your name?"], "d1_first_meeting", now=T0,
        )
        self.assertEqual(len(created), 2)
        # Advance the first item's schedule via a review.
        item = self.store.get("u1", "Nice to meet you.")
        reviewed = apply_review(item, Rating.GOOD, T0 + timedelta(days=1))
        self.store.upsert(reviewed)
        # Re-using the same expression in a later turn must NOT reset the
        # schedule — that's the whole point of the SRS curve.
        again = self.agent.enqueue_used(
            "u1", ["Nice to meet you."], "d2_some_other", now=T0 + timedelta(days=2),
        )
        self.assertEqual(again, [], "re-use should not create or reset")
        self.assertGreater(self.store.get("u1", "Nice to meet you.").reps, 0)

    async def test_due_items_pairs_with_context_variations(self):
        self.agent.enqueue_used("u1", ["I'd like to check in"], "d4_hotel", now=T0)
        # Tomorrow it's due.
        pairs = await self.agent.due_items("u1", now=T0 + timedelta(days=1, hours=1))
        self.assertEqual(len(pairs), 1)
        _, variation = pairs[0]
        self.assertIn("I'd like to check in", variation)   # stub includes the expression

    async def test_due_items_empty_when_nothing_due(self):
        pairs = await self.agent.due_items("u1", now=T0)
        self.assertEqual(pairs, [])

    def test_record_review_unknown_raises(self):
        with self.assertRaises(KeyError):
            self.agent.record_review("u1", "never_seen", Rating.GOOD, now=T0)

    def test_count_due_increments_after_enqueue_and_time_passes(self):
        self.assertEqual(self.agent.count_due("u1", now=T0), 0)
        self.agent.enqueue_used("u1", ["hello", "thanks"], "d1_first_meeting", now=T0)
        # Not due until tomorrow.
        self.assertEqual(self.agent.count_due("u1", now=T0), 0)
        self.assertEqual(
            self.agent.count_due("u1", now=T0 + timedelta(days=1, hours=1)),
            2,
        )


class CurriculumIntegrationTest(unittest.IsolatedAsyncioTestCase):
    """Curriculum.G3 fires when SRS has enough due items — proves the loop is
    closed: conversation -> SRS enqueue -> Curriculum sees pressure -> forces
    SRS review back into the next activity."""

    async def test_due_count_feeds_curriculum_g3(self):
        from app.agents.curriculum import SRS_DUE_FORCE, CurriculumPath
        from app.content.registry import ALL_SCENARIOS
        from app.curriculum.schema import LearningState
        from app.llm.client import LLMResponse

        store = InMemorySrsStore()
        agent = SrsAgent(store, llm=None)
        # Simulate SRS_DUE_FORCE expressions used a day ago — now all due.
        expressions = [f"expr_{i}" for i in range(SRS_DUE_FORCE)]
        agent.enqueue_used("u1", expressions, "d1_first_meeting",
                           now=T0 - timedelta(days=1, hours=2))
        due_count = agent.count_due("u1", now=T0)
        self.assertGreaterEqual(due_count, SRS_DUE_FORCE)

        # Curriculum receives this count; G3 must force include_srs_review=True.
        class FakeLLM:
            async def complete(self, **_):
                # LLM tries to omit SRS review — server-side G3 should override.
                import json
                return LLMResponse(text=json.dumps({
                    "scenario_id": "d1_first_meeting", "target_cefr": "A1",
                    "rationale_ko": "x", "include_srs_review": False,
                    "estimated_minutes": 7,
                }), model="fake")

        rec = await CurriculumPath(FakeLLM()).recommend_next(
            LearningState(learner_cefr="A1", due_srs_count=due_count),
            list(ALL_SCENARIOS.values()),
        )
        self.assertTrue(rec.include_srs_review,
                        "Curriculum G3 should force SRS review under due-count pressure")


if __name__ == "__main__":
    unittest.main()
