"""Stdlib-only verification of the real-time conversation flow.

Run from backend/:  python3 -m unittest -v
No third-party deps required (the Anthropic SDK is only imported lazily by
ClaudeClient, which this test does not use).
"""
from __future__ import annotations

import unittest
from typing import List

from app.agents.base import LearnerProfile, TurnContext, i_plus_one
from app.agents.orchestrator import Orchestrator
from app.content.domain1_self_intro import FIRST_MEETING
from app.llm.client import LLMResponse, Message
from app.llm.models import Tier


class FakeLLMClient:
    """Records calls and returns a canned reply — stands in for ClaudeClient."""

    def __init__(self) -> None:
        self.calls: List[dict] = []

    async def complete(self, *, tier, system, messages, max_tokens=512, temperature=0.6):
        self.calls.append({
            "tier": tier,
            "system": system,
            "messages": messages,
            "max_tokens": max_tokens,
        })
        return LLMResponse(
            text="Nice to meet you! I'm a software engineer. What do you do?",
            model="fake",
        )


class ConversationFlowTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.llm = FakeLLMClient()
        self.orch = Orchestrator(self.llm)
        self.learner = LearnerProfile(id="u1", cefr_overall="A1", affective_tone="anxious")

    async def test_realtime_reply_and_async_jobs(self):
        ctx = TurnContext(
            learner=self.learner,
            scenario=FIRST_MEETING,
            history=[Message(role="assistant", content=FIRST_MEETING.opening_line)],
            user_text="My name is Jisoo. Nice to meet you.",
            stt_confidence=0.92,
        )
        result = await self.orch.handle_turn(ctx)

        # 1. Produces a spoken reply.
        self.assertTrue(result.reply_text)
        # 2. Conversation Partner ran on the REALTIME tier (low latency).
        self.assertEqual(self.llm.calls[0]["tier"], Tier.REALTIME)
        # 3. Deep-feedback agents are scheduled off the critical path.
        self.assertIn("error_correction", result.async_jobs)
        self.assertIn("pronunciation_coach", result.async_jobs)  # audio turn
        # 4. Target expression "Nice to meet you." detected -> SRS scheduled.
        self.assertIn("Nice to meet you.", result.used_expressions)
        self.assertIn("spaced_repetition", result.async_jobs)

    async def test_low_stt_confidence_flags_unclear_audio(self):
        ctx = TurnContext(
            learner=self.learner,
            scenario=FIRST_MEETING,
            user_text="mumble mumble",
            stt_confidence=0.2,
        )
        await self.orch.handle_turn(ctx)
        last_user_msg = self.llm.calls[0]["messages"][-1].content
        self.assertIn("unclear audio", last_user_msg)

    def test_system_prompt_caches_persona_not_learner_state(self):
        from app.agents.conversation_partner import ConversationPartner

        ctx = TurnContext(learner=self.learner, scenario=FIRST_MEETING, user_text="hi")
        blocks = ConversationPartner(self.llm)._system(ctx)
        self.assertTrue(blocks[0].cache, "persona block should be cacheable")
        self.assertFalse(blocks[1].cache, "dynamic learner state must not be cached")

    def test_i_plus_one(self):
        self.assertEqual(i_plus_one("A1"), "A2")
        self.assertEqual(i_plus_one("B1"), "B2")
        self.assertEqual(i_plus_one("C2"), "C2")  # capped


if __name__ == "__main__":
    unittest.main()
