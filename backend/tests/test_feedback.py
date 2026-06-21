"""Stdlib-only verification of the Phase 1 deep-feedback path.

Covers:
  - Error Correction: JSON parsing, max-2 selection, anxiety gate (show_now=False),
    fenced ```json output tolerance.
  - Pronunciation Coach: deterministic Korean-L1 phoneme mapping, prosody note,
    minimal-pair drills.
  - Feedback Runner: concurrent execution, exception isolation, srs passthrough.
  - JSON util: ```json fences, surrounding prose, malformed input.
"""
from __future__ import annotations

import json
import unittest

from app.agents.base import LearnerProfile, TurnContext
from app.agents.error_correction import ErrorCorrection
from app.agents.pronunciation_coach import PronunciationCoach
from app.content.domain1_self_intro import FIRST_MEETING
from app.feedback.runner import FeedbackRunner
from app.llm.client import LLMResponse
from app.llm.json_utils import extract_json
from app.llm.models import Tier
from app.voice.pronunciation import PronunciationScore


class FakeLLM:
    """Configurable fake — set ``next_text`` per test, asserts tier via .calls."""

    def __init__(self, next_text: str = "{}") -> None:
        self.next_text = next_text
        self.calls = []

    async def complete(self, *, tier, system, messages, max_tokens=512, temperature=0.6):
        self.calls.append({"tier": tier, "system": system, "messages": messages})
        return LLMResponse(text=self.next_text, model="fake")


def _ctx(tone: str = "ok", text: str = "I go yesterday to library") -> TurnContext:
    return TurnContext(
        learner=LearnerProfile(id="u1", cefr_overall="A1", affective_tone=tone),
        scenario=FIRST_MEETING,
        user_text=text,
    )


class ErrorCorrectionTest(unittest.IsolatedAsyncioTestCase):
    async def test_parses_structured_report_and_caps_to_max(self):
        llm = FakeLLM(json.dumps({
            "errors": [
                {"span": "go", "error_type": "tense", "correction": "went",
                 "explanation_ko": "과거시제 went", "feedback_mode": "implicit_recast",
                 "severity": "high"},
                {"span": "to library", "error_type": "article",
                 "correction": "to the library", "explanation_ko": "정관사 the",
                 "feedback_mode": "explicit", "severity": "medium"},
                # Third error should be dropped — selective focus pedagogy.
                {"span": "x", "error_type": "other", "correction": "y",
                 "explanation_ko": "x", "feedback_mode": "implicit_recast",
                 "severity": "low"},
            ],
            "praise": "시간 표현을 적극적으로 시도했어요!",
        }))
        report = await ErrorCorrection(llm).analyze(_ctx())
        # Ran on BALANCED tier (Sonnet) per AGENTS.md §Agent 3.
        self.assertEqual(llm.calls[0]["tier"], Tier.BALANCED)
        self.assertEqual(len(report.errors), 2)               # capped
        self.assertEqual(report.errors[0].correction, "went")
        self.assertTrue(report.praise)
        self.assertTrue(report.show_now)                       # not anxious

    async def test_anxiety_gate_hides_feedback(self):
        llm = FakeLLM(json.dumps({
            "errors": [{"span": "go", "error_type": "tense", "correction": "went",
                        "explanation_ko": "x", "feedback_mode": "implicit_recast",
                        "severity": "high"}],
            "praise": "잘 했어요",
        }))
        report = await ErrorCorrection(llm).analyze(_ctx(tone="anxious"))
        # Errors are still computed (for the session summary) but not shown now.
        self.assertFalse(report.show_now)
        self.assertEqual(len(report.errors), 1)

    async def test_handles_json_fence_and_prose(self):
        llm = FakeLLM(
            "Sure! Here is the analysis:\n```json\n"
            + json.dumps({"errors": [], "praise": "발음 명료해요"})
            + "\n```"
        )
        report = await ErrorCorrection(llm).analyze(_ctx())
        self.assertEqual(report.errors, [])
        self.assertEqual(report.praise, "발음 명료해요")

    async def test_malformed_output_degrades_gracefully(self):
        report = await ErrorCorrection(FakeLLM("garbage not json")).analyze(_ctx())
        self.assertEqual(report.errors, [])
        self.assertEqual(report.praise, "")  # no crash


class PronunciationCoachTest(unittest.IsolatedAsyncioTestCase):
    async def test_maps_korean_l1_phonemes_to_tips_and_drills(self):
        score = PronunciationScore(
            accuracy=72.0, fluency=70.0, completeness=100.0, prosody=55.0,
            weak_phonemes=["/r/", "/θ/"],
            per_word={"really": 42.0, "three": 38.0, "name": 88.0},
        )
        fb = await PronunciationCoach(llm=None).coach(score, reference_text="really three")
        self.assertEqual(fb.weak_phonemes, ["/r/", "/θ/"])
        # Minimal pairs from the KB for /r/ and /θ/.
        self.assertIn("rice / lice", fb.minimal_pairs)
        self.assertIn("think / sink", fb.minimal_pairs)
        # Low-prosody triggers Korean final-consonant note.
        self.assertIn("받침", fb.prosody_note)
        # Low-scoring words get focus; high-scoring 'name' does not.
        words = [w["word"] for w in fb.word_focus]
        self.assertIn("really", words)
        self.assertIn("three", words)
        self.assertNotIn("name", words)
        # Deterministic summary (no LLM).
        self.assertIn("72", fb.overall)

    async def test_unknown_phonemes_do_not_crash(self):
        score = PronunciationScore(
            accuracy=80.0, fluency=80.0, completeness=100.0, prosody=80.0,
            weak_phonemes=["/xyz/"],  # not in KB
            per_word={},
        )
        fb = await PronunciationCoach(llm=None).coach(score)
        self.assertEqual(fb.minimal_pairs, [])
        self.assertEqual(fb.prosody_note, "")  # not triggered


class FeedbackRunnerTest(unittest.IsolatedAsyncioTestCase):
    async def test_runs_error_and_pronunciation_concurrently(self):
        llm = FakeLLM(json.dumps({"errors": [], "praise": "잘했어요"}))
        runner = FeedbackRunner(llm)
        score = PronunciationScore(
            accuracy=70.0, fluency=70.0, completeness=100.0, prosody=70.0,
            weak_phonemes=["/r/"], per_word={},
        )
        bundle = await runner.run(
            _ctx(), used_expressions=["Nice to meet you."], pronunciation_score=score
        )
        self.assertIsNotNone(bundle.error_report)
        self.assertIsNotNone(bundle.pronunciation)
        self.assertEqual(bundle.srs_enqueued, ["Nice to meet you."])

    async def test_skips_pronunciation_when_score_absent(self):
        llm = FakeLLM(json.dumps({"errors": [], "praise": ""}))
        bundle = await FeedbackRunner(llm).run(_ctx())
        self.assertIsNone(bundle.pronunciation)
        self.assertIsNotNone(bundle.error_report)


class JsonUtilTest(unittest.TestCase):
    def test_handles_fences_and_embedded_objects(self):
        self.assertEqual(extract_json('```json\n{"a":1}\n```'), {"a": 1})
        self.assertEqual(extract_json("prefix {\"b\": 2} suffix"), {"b": 2})
        self.assertEqual(extract_json("[1,2,3]"), [1, 2, 3])
        self.assertIsNone(extract_json(""))
        self.assertIsNone(extract_json("totally not json"))


if __name__ == "__main__":
    unittest.main()
