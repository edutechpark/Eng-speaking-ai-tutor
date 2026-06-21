"""Structured feedback artifacts produced on the async (deep-feedback) path.

These are the learner-facing cards assembled AFTER the spoken reply, so they
never delay the real-time turn (DEVELOPMENT_PLAN §5/§6). All pure dataclasses
-> unit-testable, JSON-serializable for the API/WS layer.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class ErrorItem:
    span: str               # the learner's text fragment
    error_type: str         # tense | article | word_choice | preposition | ...
    correction: str         # corrected form
    explanation_ko: str     # short Korean explanation
    feedback_mode: str = "implicit_recast"  # implicit_recast | explicit
    severity: str = "medium"                 # low | medium | high


@dataclass
class ErrorReport:
    errors: List[ErrorItem] = field(default_factory=list)
    praise: str = ""        # always offer encouragement (competence/SDT)
    show_now: bool = True   # False => fold into session summary (anxiety gate)


@dataclass
class PronunciationFeedback:
    weak_phonemes: List[str] = field(default_factory=list)
    word_focus: List[Dict[str, object]] = field(default_factory=list)  # {word, score, tip_ko}
    minimal_pairs: List[str] = field(default_factory=list)
    prosody_note: str = ""
    overall: str = ""       # one-line encouraging summary


@dataclass
class FeedbackBundle:
    """Everything pushed after a turn. Any field may be None/empty."""
    error_report: ErrorReport | None = None
    pronunciation: PronunciationFeedback | None = None
    srs_enqueued: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        def serialize(obj):
            if obj is None:
                return None
            if hasattr(obj, "__dataclass_fields__"):
                return {k: serialize(getattr(obj, k)) for k in obj.__dataclass_fields__}
            if isinstance(obj, list):
                return [serialize(x) for x in obj]
            return obj

        return {
            "error_report": serialize(self.error_report),
            "pronunciation": serialize(self.pronunciation),
            "srs_enqueued": self.srs_enqueued,
        }
