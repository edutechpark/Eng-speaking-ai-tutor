"""Content data model (Backward Design: goal -> can-do -> expressions -> activity).

Pure dataclasses, no external deps — shared by agents and the (future)
Content Generator output. CEFR levels: A1, A2, B1 for Phase 0 living-English.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class Scenario:
    id: str
    domain: int                 # 1..5 (see DEVELOPMENT_PLAN §4)
    title: str
    cefr_target: str            # "A1" | "A2" | "B1"
    ai_role: str                # role the Conversation Partner plays
    can_do: str                 # the Can-Do mastery goal (CEFR-style)
    key_expressions: List[str]  # target expressions (feed SRS on use)
    opening_line: str           # AI's first utterance to open the scene


@dataclass(frozen=True)
class Domain:
    number: int
    name: str
    scenarios: List[Scenario] = field(default_factory=list)
