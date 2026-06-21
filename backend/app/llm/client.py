"""LLM client abstraction.

Agents depend on the ``LLMClient`` protocol, never on the Anthropic SDK
directly. This keeps the agent layer unit-testable with a fake client and
lets us swap providers. ``ClaudeClient`` is the production implementation;
it lazily imports the SDK so importing this module never requires it.

Prompt caching: ``CacheBlock`` system segments are emitted with
``cache_control={"type": "ephemeral"}`` so repeated agent system prompts,
domain content packs, and learner profiles are cached (cost/latency, §8).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import AsyncIterator, Dict, List, Optional, Protocol, runtime_checkable

from app.llm.models import DEFAULT_MODELS, Tier
from app.logging_conf import get_trace_id

log = logging.getLogger("llm")


@dataclass
class Message:
    role: str  # "user" | "assistant"
    content: str


@dataclass
class CacheBlock:
    """A system-prompt segment. ``cache=True`` marks it for prompt caching."""
    text: str
    cache: bool = False


@dataclass
class LLMResponse:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    latency_ms: int = 0


@runtime_checkable
class LLMClient(Protocol):
    async def complete(
        self,
        *,
        tier: Tier,
        system: List[CacheBlock],
        messages: List[Message],
        max_tokens: int = 512,
        temperature: float = 0.6,
    ) -> LLMResponse:
        ...

    def complete_stream(
        self,
        *,
        tier: Tier,
        system: List[CacheBlock],
        messages: List[Message],
        max_tokens: int = 160,
        temperature: float = 0.7,
    ) -> AsyncIterator[str]:
        """Yield text chunks as they arrive (drives < 1.2s voice turn latency).

        Implementations should yield each token/chunk as soon as it is decoded
        so the WS layer can pipe directly into streaming TTS. Returning an
        async iterator (not a coroutine) lets callers ``async for`` over it.
        """
        ...


class ClaudeClient:
    """Production client backed by ``anthropic.AsyncAnthropic``."""

    def __init__(
        self,
        api_key: str,
        model_overrides: Optional[Dict[Tier, str]] = None,
    ) -> None:
        self._api_key = api_key
        self._models = {**DEFAULT_MODELS, **(model_overrides or {})}
        self._client = None  # lazily created

    def _ensure_client(self):
        if self._client is None:
            from anthropic import AsyncAnthropic  # lazy import

            self._client = AsyncAnthropic(api_key=self._api_key)
        return self._client

    def _system_blocks(self, system: List[CacheBlock]) -> List[dict]:
        blocks: List[dict] = []
        for b in system:
            block: dict = {"type": "text", "text": b.text}
            if b.cache:
                block["cache_control"] = {"type": "ephemeral"}
            blocks.append(block)
        return blocks

    async def complete(
        self,
        *,
        tier: Tier,
        system: List[CacheBlock],
        messages: List[Message],
        max_tokens: int = 512,
        temperature: float = 0.6,
    ) -> LLMResponse:
        client = self._ensure_client()
        model = self._models[tier]
        started = time.monotonic()
        resp = await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=self._system_blocks(system),
            messages=[{"role": m.role, "content": m.content} for m in messages],
        )
        latency_ms = int((time.monotonic() - started) * 1000)
        text = "".join(
            block.text for block in resp.content if getattr(block, "type", None) == "text"
        )
        usage = resp.usage
        out = LLMResponse(
            text=text,
            model=model,
            input_tokens=getattr(usage, "input_tokens", 0),
            output_tokens=getattr(usage, "output_tokens", 0),
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            latency_ms=latency_ms,
        )
        log.info(
            "llm.complete",
            extra={"data": {
                "trace_id": get_trace_id(), "tier": tier.value, "model": model,
                "in": out.input_tokens, "out": out.output_tokens,
                "cache_read": out.cache_read_tokens, "latency_ms": latency_ms,
            }},
        )
        return out

    async def complete_stream(
        self,
        *,
        tier: Tier,
        system: List[CacheBlock],
        messages: List[Message],
        max_tokens: int = 160,
        temperature: float = 0.7,
    ) -> AsyncIterator[str]:
        """Stream text deltas from anthropic.messages.stream — pipes into TTS."""
        client = self._ensure_client()
        model = self._models[tier]
        started = time.monotonic()
        async with client.messages.stream(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=self._system_blocks(system),
            messages=[{"role": m.role, "content": m.content} for m in messages],
        ) as stream:
            async for chunk in stream.text_stream:
                yield chunk
        latency_ms = int((time.monotonic() - started) * 1000)
        log.info(
            "llm.stream",
            extra={"data": {
                "trace_id": get_trace_id(), "tier": tier.value, "model": model,
                "latency_ms": latency_ms,
            }},
        )
