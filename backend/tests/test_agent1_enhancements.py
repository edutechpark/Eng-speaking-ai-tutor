"""Stdlib-only verification of Agent 1 (Conversation Partner) enhancements.

Covers:
  - respond_stream yields chunks via complete_stream (drives TTS streaming).
  - Orchestrator.handle_turn_stream emits delta events then a terminal result.
  - History summarization triggers above HISTORY_SUMMARIZE_AT, compresses
    older turns into a "(previously: ...)" assistant note, and keeps the
    last N raw turns.
  - Pushed-output nudge (Swain) is injected into the system prompt ONLY when
    the learner's utterance is very short.
  - suggest_followup returns the four-key ZPD scaffold even when the LLM
    output is malformed (safe defaults).
"""
from __future__ import annotations

import json
import unittest
from typing import AsyncIterator, List

from app.agents.base import LearnerProfile, TurnContext
from app.agents.conversation_partner import (
    ConversationPartner, HISTORY_KEEP_LAST, HISTORY_SUMMARIZE_AT,
    SHORT_UTTERANCE_WORD_THRESHOLD,
)
from app.agents.orchestrator import Orchestrator, OrchestratorResult
from app.content.domain1_self_intro import FIRST_MEETING
from app.llm.client import LLMResponse, Message


class FakeStreamingLLM:
    """Records calls; complete() returns ``text``; complete_stream() yields ``chunks``."""

    def __init__(self, text: str = "ok", chunks: List[str] | None = None) -> None:
        self.text = text
        self.chunks = chunks or ["Hi ", "there", "!"]
        self.calls: List[dict] = []
        self.stream_calls = 0

    async def complete(self, *, tier, system, messages, max_tokens=512, temperature=0.6):
        self.calls.append({"tier": tier, "system": system, "messages": messages})
        return LLMResponse(text=self.text, model="fake")

    async def complete_stream(
        self, *, tier, system, messages, max_tokens=160, temperature=0.7
    ) -> AsyncIterator[str]:
        self.stream_calls += 1
        self.calls.append({"tier": tier, "system": system, "messages": messages,
                           "streaming": True})
        for c in self.chunks:
            yield c


def _ctx(user_text="My name is Jisoo. Nice to meet you.", history=None, tone="ok"):
    return TurnContext(
        learner=LearnerProfile(id="u1", cefr_overall="A1", affective_tone=tone),
        scenario=FIRST_MEETING,
        history=history or [],
        user_text=user_text,
    )


class StreamingTest(unittest.IsolatedAsyncioTestCase):
    async def test_respond_stream_yields_chunks(self):
        llm = FakeStreamingLLM(chunks=["Hi", " Jisoo", "! Welcome."])
        out = []
        async for c in ConversationPartner(llm).respond_stream(_ctx()):
            out.append(c)
        self.assertEqual("".join(out), "Hi Jisoo! Welcome.")
        self.assertEqual(llm.stream_calls, 1)

    async def test_orchestrator_stream_emits_delta_then_result(self):
        llm = FakeStreamingLLM(chunks=["A", " quick", " hello"])
        events = []
        async for ev in Orchestrator(llm).handle_turn_stream(_ctx()):
            events.append(ev)
        # All deltas come first, then exactly one result.
        kinds = [k for k, _ in events]
        self.assertEqual(kinds[-1], "result")
        self.assertTrue(all(k == "delta" for k in kinds[:-1]))
        # Aggregated text matches what was streamed.
        joined = "".join(p for k, p in events if k == "delta")
        self.assertEqual(joined, "A quick hello")
        result = events[-1][1]
        self.assertIsInstance(result, OrchestratorResult)
        self.assertEqual(result.reply_text, "A quick hello")
        self.assertIn("error_correction", result.async_jobs)


class HistorySummarizationTest(unittest.IsolatedAsyncioTestCase):
    async def test_no_summary_under_threshold(self):
        llm = FakeStreamingLLM()
        history = [Message(role="user", content=f"hi {i}") for i in range(HISTORY_SUMMARIZE_AT)]
        await ConversationPartner(llm).respond(_ctx(history=history))
        # Only one call (the actual respond) — no summarization.
        self.assertEqual(len(llm.calls), 1)

    async def test_summarizes_above_threshold(self):
        # complete() returns the summary first, then the actual reply on next call.
        llm = FakeStreamingLLM(text="They met and exchanged names.")
        history = [
            Message(role="user" if i % 2 else "assistant", content=f"line {i}")
            for i in range(HISTORY_SUMMARIZE_AT + 4)
        ]
        await ConversationPartner(llm).respond(_ctx(history=history))
        # Two LLM calls now: one to summarize older turns, one for the reply.
        self.assertEqual(len(llm.calls), 2)
        # The reply call's history was compressed: prev-summary note + last N raw.
        reply_messages = llm.calls[1]["messages"]
        # First message should be the "(previously: ...)" injected note.
        self.assertTrue(reply_messages[0].content.startswith("(previously:"))
        # Plus the kept tail (HISTORY_KEEP_LAST) plus the new user_text => keep+2.
        # We just assert it's much shorter than the original history.
        self.assertLess(len(reply_messages), len(history))
        self.assertLessEqual(len(reply_messages), HISTORY_KEEP_LAST + 2)


class PushedOutputNudgeTest(unittest.IsolatedAsyncioTestCase):
    async def test_short_utterance_triggers_open_question_nudge(self):
        llm = FakeStreamingLLM()
        await ConversationPartner(llm).respond(_ctx(user_text="yes"))
        dynamic_block = llm.calls[-1]["system"][1].text
        self.assertIn("open-ended", dynamic_block)

    async def test_long_utterance_omits_nudge(self):
        llm = FakeStreamingLLM()
        # > SHORT_UTTERANCE_WORD_THRESHOLD words
        await ConversationPartner(llm).respond(
            _ctx(user_text="I would love to learn more about your team and projects.")
        )
        dynamic_block = llm.calls[-1]["system"][1].text
        self.assertNotIn("open-ended", dynamic_block)

    def test_threshold_is_sane(self):
        self.assertLessEqual(SHORT_UTTERANCE_WORD_THRESHOLD, 5)


class SuggestFollowupTest(unittest.IsolatedAsyncioTestCase):
    async def test_returns_three_levels_and_ko_note(self):
        llm = FakeStreamingLLM(text=json.dumps({
            "level_1_word": "work",
            "level_2_phrase": "I work at",
            "level_3_model_sentence": "I work at a small fintech in Seoul.",
            "ko_note": "직장 이야기로 자연스럽게 이어가 보세요.",
        }))
        hint = await ConversationPartner(llm).suggest_followup(_ctx())
        self.assertEqual(hint["level_1_word"], "work")
        self.assertEqual(hint["level_2_phrase"], "I work at")
        self.assertTrue(hint["level_3_model_sentence"])
        self.assertTrue(hint["ko_note"])

    async def test_malformed_hint_falls_back_to_safe_defaults(self):
        hint = await ConversationPartner(FakeStreamingLLM(text="not json")).suggest_followup(_ctx())
        # All four keys always present so the UI never crashes.
        self.assertEqual(set(hint.keys()),
                         {"level_1_word", "level_2_phrase", "level_3_model_sentence", "ko_note"})
        self.assertEqual(hint["level_1_word"], "")


if __name__ == "__main__":
    unittest.main()
