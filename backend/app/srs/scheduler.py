"""Simplified FSRS-style spaced-repetition scheduler.

Not the full FSRS-5 (which has 17 fitted parameters and a retrievability
exponent based on power-law forgetting). This is a clean, deterministic,
unit-testable approximation that captures the essential pedagogy:

  * AGAIN collapses stability toward MIN_STABILITY (re-expose tomorrow).
  * GOOD multiplies stability — the curve expands as memory consolidates.
  * EASY accelerates more aggressively.
  * HARD inches forward without much expansion.
  * Difficulty drifts up on failures, down on EASY — items the learner
    consistently struggles with stay closer to MIN_STABILITY.

All functions are pure: ``now`` is injected so tests are time-deterministic
and the scheduler can be replayed against historical data.

Reference: Ebbinghaus 1885 (forgetting curve), FSRS algorithm family
(github.com/open-spaced-repetition/fsrs4anki). Constants tuned for adult
ESL daily-practice usage, not raw vocabulary memorization.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.srs.schema import Rating, SrsItem

# ── Tunable constants ─────────────────────────────────────────────────
INITIAL_DIFFICULTY = 0.30                         # 0..1
INITIAL_STABILITY_DAYS = 1.0                      # first review tomorrow
MIN_STABILITY_DAYS = 0.5                          # never collapse below 12h
MAX_STABILITY_DAYS = 365.0                        # cap a year out

# Multiplicative stability update per rating (FSRS-inspired).
_STABILITY_MULT = {
    Rating.AGAIN: 0.20,
    Rating.HARD: 1.20,
    Rating.GOOD: 2.50,
    Rating.EASY: 4.00,
}

# Additive difficulty update — higher difficulty shortens future intervals.
_DIFFICULTY_DELTA = {
    Rating.AGAIN: +0.15,
    Rating.HARD: +0.05,
    Rating.GOOD: 0.00,
    Rating.EASY: -0.05,
}


def init_from_use(
    *, learner_id: str, expression: str, scenario_id_origin: str, now: datetime,
) -> SrsItem:
    """Create an item from a *successful* in-context use (no review yet).

    Pedagogy: the learner just produced the expression in a real scene, so we
    don't treat it as cold — but we also don't claim mastery. First review is
    tomorrow regardless of the multiplier, classic spaced-repetition rhythm.
    """
    return SrsItem(
        learner_id=learner_id,
        expression=expression,
        scenario_id_origin=scenario_id_origin,
        stability=INITIAL_STABILITY_DAYS,
        difficulty=INITIAL_DIFFICULTY,
        reps=0,
        due_at=now + timedelta(days=INITIAL_STABILITY_DAYS),
        created_at=now,
        last_reviewed_at=None,
    )


def apply_review(item: SrsItem, rating: Rating, now: datetime) -> SrsItem:
    """Return the item updated by one review event at ``now``."""
    # Difficulty drifts within [0, 1].
    new_difficulty = max(0.0, min(1.0, item.difficulty + _DIFFICULTY_DELTA[rating]))

    # Stability update: difficulty dampens the multiplier so hard items grow slower.
    damp = 1.0 - 0.5 * new_difficulty           # difficulty=0 -> 1.0, 1 -> 0.5
    raw = item.stability * _STABILITY_MULT[rating] * damp
    new_stability = max(MIN_STABILITY_DAYS, min(MAX_STABILITY_DAYS, raw))

    return SrsItem(
        learner_id=item.learner_id,
        expression=item.expression,
        scenario_id_origin=item.scenario_id_origin,
        stability=new_stability,
        difficulty=new_difficulty,
        reps=item.reps + 1,
        due_at=now + timedelta(days=new_stability),
        created_at=item.created_at,
        last_reviewed_at=now,
    )
