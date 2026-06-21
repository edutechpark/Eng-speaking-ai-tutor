"""Agent 0 — Orchestrator.

Owns one turn: routes the real-time path (Conversation Partner -> TTS) and
decides which deep-feedback agents to enqueue on the async path (Error
Correction, Pronunciation Coach, SRS). Routing is rule-first; an LLM call is
only used for ambiguous cases (none in Phase 0).

The Orchestrator never speaks to the learner directly — it synthesizes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import AsyncIterator, List, Optional, Tuple, Union

from app.agents.base import TurnContext
from app.agents.conversation_partner import ConversationPartner
from app.llm.client import LLMClient


@dataclass
class OrchestratorResult:
    reply_text: str
    async_jobs: List[str] = field(default_factory=list)   # to enqueue post-turn
    used_expressions: List[str] = field(default_factory=list)  # -> SRS queue


class Orchestrator:
    def __init__(self, llm: LLMClient, partner: Optional[ConversationPartner] = None) -> None:
        self._partner = partner or ConversationPartner(llm)

    @staticmethod
    def _detect_used_expressions(ctx: TurnContext) -> List[str]:
        text = ctx.user_text.lower()
        used = []
        for expr in ctx.scenario.key_expressions:
            # loose match on the stem (drop trailing placeholder/punctuation)
            stem = expr.lower().split("___")[0].strip(" .?!")
            if stem and stem in text:
                used.append(expr)
        return used

    async def handle_turn(self, ctx: TurnContext) -> OrchestratorResult:
        # Real-time path: get the spoken reply first (latency-critical).
        reply = await self._partner.respond(ctx)
        return self._finalize(ctx, reply)

    async def handle_turn_stream(
        self, ctx: TurnContext
    ) -> AsyncIterator[Tuple[str, Union[str, "OrchestratorResult"]]]:
        """Yield ('delta', chunk) for each streamed text fragment, then a
        single terminal ('result', OrchestratorResult) so the caller has both
        the streamed UX and the post-turn job list / used-expressions."""
        full: List[str] = []
        async for chunk in self._partner.respond_stream(ctx):
            full.append(chunk)
            yield ("delta", chunk)
        yield ("result", self._finalize(ctx, "".join(full).strip()))

    def _finalize(self, ctx: TurnContext, reply: str) -> OrchestratorResult:
        async_jobs = ["error_correction"]
        if ctx.stt_confidence is not None:   # audio turn -> pronunciation scores exist
            async_jobs.append("pronunciation_coach")
        async_jobs.append("learning_analytics")
        used = self._detect_used_expressions(ctx)
        if used:
            async_jobs.append("spaced_repetition")
        return OrchestratorResult(
            reply_text=reply, async_jobs=async_jobs, used_expressions=used
        )
