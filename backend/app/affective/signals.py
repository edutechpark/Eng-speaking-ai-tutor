"""Map analytics signals -> AffectiveState (pure, testable).

The ordering of the if-chain matters: more specific states (OVERWHELMED,
CONFIDENT) win over generic ones (MOMENTUM). When two signals conflict we
err on the side of the gentler tone — affective filter protection beats
challenge optimization.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.affective.schema import AffectiveState

OVERWHELMED_DUE_THRESHOLD = 10
LOW_SCORE_THRESHOLD = 50.0          # avg_score_last_7d below = struggling
HIGH_SCORE_THRESHOLD = 80.0
COMEBACK_GAP_DAYS = 7               # used by caller via days_since_last_activity
MOMENTUM_STREAK_DAYS = 3


@dataclass
class ActivitySignals:
    """The minimum slice of analytics needed to pick an AffectiveState."""
    streak_days: int
    sessions_last_7d: int
    avg_score_last_7d: float
    srs_due_today: int
    days_since_last_activity: int        # 0 = active today; None encoded as a large int


def classify(signals: ActivitySignals) -> AffectiveState:
    # 1. SRS backlog is itself evidence of prior activity — a 10+ review queue
    #    means this learner is NOT a fresh first-day case, no matter what the
    #    7-day analytics window says. Gentler tone wins to lower the bar.
    if signals.srs_due_today >= OVERWHELMED_DUE_THRESHOLD:
        return AffectiveState.OVERWHELMED

    # 2. No evidence of any activity -> first day OR comeback.
    if signals.sessions_last_7d == 0 and signals.streak_days == 0:
        if signals.days_since_last_activity >= COMEBACK_GAP_DAYS and \
           signals.days_since_last_activity < 9999:
            return AffectiveState.COMEBACK
        return AffectiveState.FIRST_DAY

    # 3. Score-based overwhelm (needs enough sessions to be a real signal).
    if signals.sessions_last_7d >= 2 and 0 < signals.avg_score_last_7d < LOW_SCORE_THRESHOLD:
        return AffectiveState.OVERWHELMED

    # 3. Streak interrupted today (was active recently, no activity today).
    if signals.streak_days >= 1 and signals.days_since_last_activity >= 1:
        return AffectiveState.STREAK_AT_RISK

    # 4. Confident = momentum + sustained high score.
    if signals.streak_days >= MOMENTUM_STREAK_DAYS and \
       signals.avg_score_last_7d >= HIGH_SCORE_THRESHOLD:
        return AffectiveState.CONFIDENT

    # 5. Momentum = 3+ day streak without confident threshold.
    if signals.streak_days >= MOMENTUM_STREAK_DAYS:
        return AffectiveState.MOMENTUM

    # 6. Building habit (1-2 day streak with activity).
    return AffectiveState.STREAK_BUILDING
