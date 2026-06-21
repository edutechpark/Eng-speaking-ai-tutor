"""Async deep-feedback runner.

Runs the non-real-time agents (Error Correction, Pronunciation Coach) AFTER the
spoken reply has been sent, so they never add to turn latency. The agents run
concurrently (asyncio.gather) and their outputs are assembled into a
FeedbackBundle that the API/WS layer pushes as a separate event.

In Phase 0/1 this executes in-process (no Redis needed). The ``FeedbackRunner``
boundary is the swap point for a real distributed queue (Celery/RQ) later —
``run`` would enqueue jobs and the bundle would arrive via a worker callback.
"""
from __future__ import annotations

import asyncio
from typing import List, Optional

from app.agents.base import TurnContext
from app.agents.error_correction import ErrorCorrection
from app.agents.pronunciation_coach import PronunciationCoach
from app.feedback.schema import FeedbackBundle
from app.llm.client import LLMClient
from app.voice.pronunciation import PronunciationScore


class FeedbackRunner:
    def __init__(self, llm: LLMClient) -> None:
        self._error_correction = ErrorCorrection(llm)
        self._pronunciation_coach = PronunciationCoach(llm)

    async def run(
        self,
        ctx: TurnContext,
        *,
        used_expressions: Optional[List[str]] = None,
        pronunciation_score: Optional[PronunciationScore] = None,
    ) -> FeedbackBundle:
        tasks = {"errors": self._error_correction.analyze(ctx)}
        if pronunciation_score is not None:
            tasks["pron"] = self._pronunciation_coach.coach(
                pronunciation_score, reference_text=ctx.user_text
            )

        results = await asyncio.gather(*tasks.values(), return_exceptions=True)
        keyed = dict(zip(tasks.keys(), results))

        error_report = keyed.get("errors")
        if isinstance(error_report, Exception):
            error_report = None
        pron = keyed.get("pron")
        if isinstance(pron, Exception):
            pron = None

        return FeedbackBundle(
            error_report=error_report,
            pronunciation=pron,
            srs_enqueued=list(used_expressions or []),
        )
