"""CEFR placement schema.

Outputs of Diagnostic (Agent 2) used to seed the learner profile so that the
real-time Conversation Partner can adapt at i+1 and Curriculum/Path can
sequence content at the learner's ZPD.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

CEFR_LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")
SKILL_AXES = ("vocab", "grammar", "fluency", "pronunciation")


@dataclass(frozen=True)
class Probe:
    """One placement question asked to the learner."""
    id: str
    cefr_target: str           # the level this probe is calibrated to
    skill: str                 # primary skill exercised
    prompt_en: str             # what the AI says to the learner
    instruction_ko: str = ""   # optional Korean scaffolding shown alongside


@dataclass
class ProbeResponse:
    probe_id: str
    text: str                  # learner's reply (transcribed or typed)


@dataclass
class CEFREstimate:
    cefr_overall: str
    skills: Dict[str, str] = field(default_factory=dict)   # axis -> CEFR
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    rationale_ko: str = ""

    def to_dict(self) -> dict:
        return {
            "cefr_overall": self.cefr_overall,
            "skills": self.skills,
            "strengths": list(self.strengths),
            "weaknesses": list(self.weaknesses),
            "rationale_ko": self.rationale_ko,
        }
