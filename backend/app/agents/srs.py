"""Agent 6 — Spaced Repetition.

Mostly an algorithm + store wrapper; the LLM only generates a *context
variation* for each due item — a one-line re-prompt that places the same
expression in a fresh scene so the learner practices transfer, not rote
recall (AGENTS.md §Agent 6: "같은 표현을 다른 맥락으로 출제").

Three operations, three tools:
  enqueue_used   — called by the API layer after each turn for expressions
                   the Orchestrator detected as used. Idempotent per
                   (learner, expression): first use creates, repeat uses leave
                   the existing schedule alone.
  due_items      — daily-review surface. Returns due SrsItems paired with a
                   fresh context variation (LLM, Haiku) or a deterministic
                   stub when no LLM is provided.
  record_review  — applies the scheduler update and persists.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from app.llm.client import CacheBlock, LLMClient, Message
from app.llm.models import Tier
from app.srs.scheduler import apply_review, init_from_use
from app.srs.schema import Rating, SrsItem
from app.srs.store import SrsStore

log = logging.getLogger("agent.srs")

_CONTEXT_VARIATION_SYSTEM = """You are an English tutor writing ONE short, NEW situation \
that lets an adult Korean learner naturally produce the target expression.

Rules:
- Output ONE short English sentence (max 20 words) describing the situation,
  ending with a prompt like "What do you say?".
- Do NOT include the answer.
- Use a DIFFERENT scene than the original ({origin}) so the learner transfers,
  not memorizes.
- Vocabulary at CEFR A1-A2 — simple, clear."""


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


class SrsAgent:
    def __init__(self, store: SrsStore, llm: Optional[LLMClient] = None) -> None:
        self._store = store
        self._llm = llm

    # ── post-turn ingestion ────────────────────────────────────────────
    def enqueue_used(
        self,
        learner_id: str,
        expressions: List[str],
        scenario_id_origin: str,
        *,
        now: Optional[datetime] = None,
    ) -> List[SrsItem]:
        """Create new items for first-time uses; leave existing schedules alone.

        Pedagogy: re-using an already-tracked expression in conversation does
        NOT reset its review schedule — that's a separate event handled by
        record_review (which gets a rating). This keeps the SRS curve honest.
        """
        n = now or _now_utc()
        created: List[SrsItem] = []
        for expr in expressions:
            existing = self._store.get(learner_id, expr)
            if existing is not None:
                continue
            item = init_from_use(
                learner_id=learner_id, expression=expr,
                scenario_id_origin=scenario_id_origin, now=n,
            )
            self._store.upsert(item)
            created.append(item)
        if created:
            log.info("srs.enqueue", extra={"data": {
                "learner": learner_id, "count": len(created),
                "scenario": scenario_id_origin,
            }})
        return created

    # ── daily review surface ───────────────────────────────────────────
    async def due_items(
        self, learner_id: str, *, limit: int = 10, now: Optional[datetime] = None,
    ) -> List[Tuple[SrsItem, str]]:
        """Return (item, context_variation) pairs ready for review."""
        n = now or _now_utc()
        items = self._store.due(learner_id, n, limit=limit)
        if not items:
            return []
        variations = await asyncio.gather(
            *(self._variation(it) for it in items), return_exceptions=True
        )
        out: List[Tuple[SrsItem, str]] = []
        for it, v in zip(items, variations):
            if isinstance(v, Exception):
                v = self._stub_variation(it)
            out.append((it, v))
        return out

    def count_due(self, learner_id: str, *, now: Optional[datetime] = None) -> int:
        return self._store.count_due(learner_id, now or _now_utc())

    # ── review event ───────────────────────────────────────────────────
    def record_review(
        self,
        learner_id: str,
        expression: str,
        rating: Rating,
        *,
        now: Optional[datetime] = None,
    ) -> SrsItem:
        item = self._store.get(learner_id, expression)
        if item is None:
            raise KeyError(f"no SRS item for ({learner_id}, {expression!r})")
        updated = apply_review(item, rating, now or _now_utc())
        return self._store.upsert(updated)

    # ── helpers ────────────────────────────────────────────────────────
    async def _variation(self, item: SrsItem) -> str:
        if self._llm is None:
            return self._stub_variation(item)
        try:
            resp = await self._llm.complete(
                tier=Tier.REALTIME,
                system=[CacheBlock(_CONTEXT_VARIATION_SYSTEM.format(
                    origin=item.scenario_id_origin), cache=True)],
                messages=[Message(
                    role="user",
                    content=f'Target expression: "{item.expression}". Give the situation now.',
                )],
                max_tokens=80,
                temperature=0.6,
            )
            return resp.text.strip() or self._stub_variation(item)
        except Exception:
            return self._stub_variation(item)

    @staticmethod
    def _stub_variation(item: SrsItem) -> str:
        return f'A new everyday situation calls for: "{item.expression}". What do you say?'
