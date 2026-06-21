"""Stdlib-only verification of Agent 8 (Motivation / Affective).

Covers:
  Signals.classify — full 6-state state matrix from deterministic inputs,
    plus the "gentler tone wins" ordering rule.
  Motivation agent — copy includes the cited number, push_copy is never
    empty, LLM polish path AND graceful fallback when LLM misbehaves.
  Tone alignment — every state maps to a tone that the rest of the system
    (Conversation Partner, Error Correction) actually accepts.
"""
from __future__ import annotations

import unittest

from app.affective.schema import AffectiveState, TONE_BY_STATE
from app.affective.signals import (
    ActivitySignals, OVERWHELMED_DUE_THRESHOLD, classify,
)
from app.agents.base import LearnerProfile  # for tone vocab alignment check
from app.agents.motivation import Motivation
from app.llm.client import LLMResponse


def _sig(**overrides) -> ActivitySignals:
    base = dict(
        streak_days=0, sessions_last_7d=0, avg_score_last_7d=0.0,
        srs_due_today=0, days_since_last_activity=9999,
    )
    base.update(overrides)
    return ActivitySignals(**base)


class StateMatrixTest(unittest.TestCase):
    def test_first_day_when_no_history(self):
        self.assertEqual(classify(_sig()), AffectiveState.FIRST_DAY)

    def test_comeback_when_inactive_long_enough(self):
        s = _sig(days_since_last_activity=14)
        self.assertEqual(classify(s), AffectiveState.COMEBACK)

    def test_overwhelmed_by_srs_backlog_overrides_streak(self):
        # Even with a streak, big SRS backlog triggers the gentler tone.
        s = _sig(streak_days=4, sessions_last_7d=4,
                 srs_due_today=OVERWHELMED_DUE_THRESHOLD,
                 avg_score_last_7d=85, days_since_last_activity=0)
        self.assertEqual(classify(s), AffectiveState.OVERWHELMED)

    def test_overwhelmed_by_low_score_requires_enough_sessions(self):
        # 2+ sessions in window AND low average -> overwhelmed
        s = _sig(streak_days=2, sessions_last_7d=3, avg_score_last_7d=40,
                 days_since_last_activity=0)
        self.assertEqual(classify(s), AffectiveState.OVERWHELMED)
        # Same score but only 1 session -> not enough signal yet.
        s = _sig(streak_days=1, sessions_last_7d=1, avg_score_last_7d=40,
                 days_since_last_activity=0)
        self.assertNotEqual(classify(s), AffectiveState.OVERWHELMED)

    def test_streak_at_risk_when_today_missed(self):
        s = _sig(streak_days=2, sessions_last_7d=2, days_since_last_activity=1)
        self.assertEqual(classify(s), AffectiveState.STREAK_AT_RISK)

    def test_confident_when_streak_plus_high_score(self):
        s = _sig(streak_days=5, sessions_last_7d=5, avg_score_last_7d=85,
                 days_since_last_activity=0)
        self.assertEqual(classify(s), AffectiveState.CONFIDENT)

    def test_momentum_when_streak_without_confident_score(self):
        s = _sig(streak_days=4, sessions_last_7d=4, avg_score_last_7d=70,
                 days_since_last_activity=0)
        self.assertEqual(classify(s), AffectiveState.MOMENTUM)

    def test_streak_building_for_one_or_two_day_streak(self):
        s = _sig(streak_days=2, sessions_last_7d=2, avg_score_last_7d=70,
                 days_since_last_activity=0)
        self.assertEqual(classify(s), AffectiveState.STREAK_BUILDING)


class ToneAlignmentTest(unittest.TestCase):
    """Every affective state must map to a tone the rest of the system
    actually understands. Guards against typo drift across modules."""

    def test_every_state_has_a_tone(self):
        for state in AffectiveState:
            self.assertIn(state, TONE_BY_STATE)

    def test_all_tones_match_learner_profile_vocabulary(self):
        # LearnerProfile.affective_tone is the consumer — these values must
        # be exactly what Conversation Partner's prompt branches on.
        valid = {"ok", "anxious", "confident"}
        for state, tone in TONE_BY_STATE.items():
            self.assertIn(tone, valid, f"{state} produces invalid tone {tone!r}")

    def test_learner_profile_accepts_each_tone(self):
        # Sanity: constructing a LearnerProfile with each tone must succeed.
        for tone in {"ok", "anxious", "confident"}:
            p = LearnerProfile(id="u1", affective_tone=tone)
            self.assertEqual(p.affective_tone, tone)


class CopyTest(unittest.IsolatedAsyncioTestCase):
    async def test_overwhelmed_copy_cites_due_count(self):
        card = await Motivation(llm=None).today(
            _sig(srs_due_today=12, days_since_last_activity=0)
        )
        self.assertEqual(card.state, AffectiveState.OVERWHELMED)
        self.assertIn("12", card.encouragement_ko)
        self.assertIn("12", card.push_copy)

    async def test_confident_copy_cites_streak_and_score(self):
        card = await Motivation(llm=None).today(_sig(
            streak_days=5, sessions_last_7d=5, avg_score_last_7d=88,
            days_since_last_activity=0,
        ))
        self.assertEqual(card.state, AffectiveState.CONFIDENT)
        self.assertIn("5", card.encouragement_ko)
        self.assertIn("88", card.encouragement_ko)

    async def test_first_day_copy_offers_low_pressure_entry(self):
        card = await Motivation(llm=None).today(_sig())
        self.assertEqual(card.state, AffectiveState.FIRST_DAY)
        self.assertEqual(card.tone, "anxious")
        # First-day CTA should not push the learner hard.
        self.assertIn("가볍게", card.cta_label_ko)

    async def test_push_copy_always_non_empty(self):
        """Push notifications never fire blank — every state has a line."""
        for state in AffectiveState:
            # Build a minimal signal set that will *probably* land on this state.
            sig = {
                AffectiveState.FIRST_DAY:      _sig(),
                AffectiveState.COMEBACK:       _sig(days_since_last_activity=10),
                AffectiveState.STREAK_BUILDING:_sig(streak_days=1, sessions_last_7d=1,
                                                   days_since_last_activity=0),
                AffectiveState.MOMENTUM:       _sig(streak_days=4, sessions_last_7d=4,
                                                   days_since_last_activity=0, avg_score_last_7d=65),
                AffectiveState.CONFIDENT:      _sig(streak_days=4, sessions_last_7d=4,
                                                   days_since_last_activity=0, avg_score_last_7d=85),
                AffectiveState.STREAK_AT_RISK: _sig(streak_days=3, sessions_last_7d=3,
                                                   days_since_last_activity=1),
                AffectiveState.OVERWHELMED:    _sig(srs_due_today=15, days_since_last_activity=0),
            }[state]
            card = await Motivation(llm=None).today(sig)
            self.assertTrue(card.push_copy.strip(),
                            f"empty push_copy for actual state {card.state}")


class LlmPolishTest(unittest.IsolatedAsyncioTestCase):
    async def test_llm_output_replaces_template(self):
        class FakeLLM:
            async def complete(self, **_):
                return LLMResponse(text='"오늘 한 줄만 시작해 봐요"', model="fake")
        card = await Motivation(FakeLLM()).today(_sig())
        # Surrounding quotes stripped; LLM text used.
        self.assertEqual(card.encouragement_ko, "오늘 한 줄만 시작해 봐요")

    async def test_llm_failure_falls_back_silently(self):
        class BoomLLM:
            async def complete(self, **_):
                raise RuntimeError("provider down")
        card = await Motivation(BoomLLM()).today(_sig())
        # Fallback template is non-empty and state-appropriate.
        self.assertTrue(card.encouragement_ko)
        self.assertEqual(card.state, AffectiveState.FIRST_DAY)

    async def test_llm_empty_output_keeps_template(self):
        class EmptyLLM:
            async def complete(self, **_):
                return LLMResponse(text="   ", model="fake")
        card = await Motivation(EmptyLLM()).today(_sig())
        self.assertTrue(card.encouragement_ko.strip())


if __name__ == "__main__":
    unittest.main()
