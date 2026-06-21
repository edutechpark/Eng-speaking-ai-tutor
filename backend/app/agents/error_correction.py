"""Agent 3 — Error Correction (async / deep-feedback path).

Pedagogy (AGENTS.md §Agent 3):
  - Long interaction: prefer implicit recast; explicit only when severity high
    and the learner is not anxious.
  - Selective focus: surface at most 1-2 errors per turn (the ones that most
    impede communication). Over-correction raises the affective filter.
  - Always pair with one genuine praise (competence, SDT).
  - Anxiety gate: if the learner is anxious, do not interrupt -> show_now=False
    (errors fold into the end-of-session summary instead).

Outputs a structured ErrorReport (BALANCED tier).
"""
from __future__ import annotations

from typing import List

from app.agents.base import TurnContext
from app.feedback.schema import ErrorItem, ErrorReport
from app.llm.client import CacheBlock, LLMClient, Message
from app.llm.json_utils import extract_json
from app.llm.models import Tier

MAX_ERRORS_DEFAULT = 2

_SYSTEM = """You are an English error-correction analyst for an adult Korean learner.
Analyze ONLY the learner's latest utterance for errors that impede communication.

Return STRICT JSON (no prose) with this shape:
{{
  "errors": [
    {{"span": "<learner text>", "error_type": "tense|article|preposition|word_choice|agreement|other",
      "correction": "<fixed form>", "explanation_ko": "<짧은 한국어 설명>",
      "feedback_mode": "implicit_recast|explicit", "severity": "low|medium|high"}}
  ],
  "praise": "<one specific encouraging line in Korean>"
}}

RULES:
- Report at MOST {max_errors} errors — pick the ones that most hurt understanding.
- Learner CEFR is {cefr}: ignore nitpicks above their level.
- Default feedback_mode to "implicit_recast"; use "explicit" only for high severity.
- If there are no meaningful errors, return "errors": [] and still give praise.
- explanation_ko must be one short, friendly Korean sentence."""


class ErrorCorrection:
    def __init__(self, llm: LLMClient, max_errors: int = MAX_ERRORS_DEFAULT) -> None:
        self._llm = llm
        self._max_errors = max_errors

    async def analyze(self, ctx: TurnContext) -> ErrorReport:
        system = [
            CacheBlock(
                _SYSTEM.format(max_errors=self._max_errors, cefr=ctx.learner.cefr_overall),
                cache=True,
            )
        ]
        resp = await self._llm.complete(
            tier=Tier.BALANCED,
            system=system,
            messages=[Message(role="user", content=ctx.user_text)],
            max_tokens=400,
            temperature=0.2,  # low temp for consistent structured output
        )
        report = self._parse(resp.text)

        # Anxiety gate: never interrupt an anxious learner mid-flow.
        if ctx.learner.affective_tone == "anxious":
            report.show_now = False
        return report

    def _parse(self, text: str) -> ErrorReport:
        data = extract_json(text) or {}
        raw_errors = data.get("errors", []) if isinstance(data, dict) else []
        errors: List[ErrorItem] = []
        for e in raw_errors[: self._max_errors]:
            if not isinstance(e, dict):
                continue
            errors.append(
                ErrorItem(
                    span=str(e.get("span", "")),
                    error_type=str(e.get("error_type", "other")),
                    correction=str(e.get("correction", "")),
                    explanation_ko=str(e.get("explanation_ko", "")),
                    feedback_mode=str(e.get("feedback_mode", "implicit_recast")),
                    severity=str(e.get("severity", "medium")),
                )
            )
        praise = str(data.get("praise", "")) if isinstance(data, dict) else ""
        return ErrorReport(errors=errors, praise=praise, show_now=True)
