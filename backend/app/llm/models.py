"""Model tiers and routing.

Three Claude tiers map to the agent latency/quality needs from AGENTS.md:
  REALTIME (Haiku 4.5)  — conversation partner, pronunciation tips, nudges
  BALANCED (Sonnet 4.6) — orchestrator, error correction, curriculum, analytics
  DEEP     (Opus 4.7)   — diagnostic, content generation, mastery assessment
"""
from __future__ import annotations

import enum


class Tier(str, enum.Enum):
    REALTIME = "realtime"
    BALANCED = "balanced"
    DEEP = "deep"


# Defaults; overridable via Settings (MODEL_REALTIME / MODEL_BALANCED / MODEL_DEEP).
DEFAULT_MODELS = {
    Tier.REALTIME: "claude-haiku-4-5",
    Tier.BALANCED: "claude-sonnet-4-6",
    Tier.DEEP: "claude-opus-4-7",
}
