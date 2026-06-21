"""Speech-to-text adapters (Protocol + factory).

``StubSTT`` lets the full voice pipeline run end-to-end without API keys.
``DeepgramSTT`` is the production adapter; the SDK is imported lazily inside
``transcribe`` so this module stays importable in tests/CI without the
``deepgram-sdk`` package installed (matches the ``ClaudeClient`` pattern).

ASR robustness to non-native (Korean L1) accents is the key selection
criterion (SKILLS.md §B); benchmark before launch.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional, Protocol

from app.voice.errors import ProviderNotConfigured, ProviderUnavailable

log = logging.getLogger("voice.stt")


@dataclass
class STTResult:
    text: str
    confidence: float  # 0..1; low values let the partner ask the learner to repeat


class STT(Protocol):
    async def transcribe(self, audio: bytes, *, language: str = "en-US") -> STTResult:
        ...


class StubSTT:
    """Echoes a fixed phrase; lets the pipeline run end-to-end without a provider."""

    async def transcribe(self, audio: bytes, *, language: str = "en-US") -> STTResult:
        return STTResult(text="Hello, my name is Jisoo. Nice to meet you.", confidence=0.95)


class DeepgramSTT:
    """Deepgram prerecorded transcription.

    The WebSocket voice endpoint buffers an entire utterance before calling
    STT (the audio is short — single turn), so the prerecorded REST API is
    a better fit than streaming for Phase 1: simpler error model, same
    latency in practice. Switch to ``deepgram.listen.asynclive`` when we
    move to true mid-turn streaming.
    """

    DEFAULT_MODEL = "nova-2"

    def __init__(self, api_key: str, *, model: Optional[str] = None) -> None:
        if not api_key:
            raise ProviderNotConfigured("DEEPGRAM_API_KEY is empty")
        self._api_key = api_key
        self._model = model or self.DEFAULT_MODEL
        self._client = None

    def _ensure_client(self):
        if self._client is not None:
            return self._client
        try:
            from deepgram import DeepgramClient  # lazy
        except ImportError as e:               # pragma: no cover - SDK absent
            raise ProviderNotConfigured(
                "deepgram-sdk not installed; `pip install -e .[voice]`"
            ) from e
        self._client = DeepgramClient(self._api_key)
        return self._client

    async def transcribe(self, audio: bytes, *, language: str = "en-US") -> STTResult:
        if not audio:
            return STTResult(text="", confidence=0.0)
        client = self._ensure_client()
        try:
            from deepgram import PrerecordedOptions
            opts = PrerecordedOptions(
                model=self._model, language=language,
                smart_format=True, punctuate=True,
            )
            # See https://developers.deepgram.com/docs/getting-started-with-pre-recorded-audio
            resp = await client.listen.asyncrest.v("1").transcribe_file(
                {"buffer": audio}, opts,
            )
        except Exception as e:                  # pragma: no cover - real API
            log.warning("deepgram.transcribe_failed", extra={"data": {"err": str(e)}})
            raise ProviderUnavailable(f"deepgram transcribe failed: {e}") from e

        # Response shape: results.channels[0].alternatives[0].{transcript, confidence}.
        try:
            alt = resp.results.channels[0].alternatives[0]
            text = (alt.transcript or "").strip()
            confidence = float(alt.confidence or 0.0)
        except (AttributeError, IndexError, TypeError):
            text, confidence = "", 0.0
        return STTResult(text=text, confidence=confidence)


def make_stt(provider: str, *, deepgram_key: str = "", azure_key: str = "") -> STT:
    """Factory — falls back to StubSTT when the requested provider lacks creds.

    Keeps dev frictionless: setting ``STT_PROVIDER=deepgram`` without a key
    quietly uses the stub rather than crashing the app at startup.
    """
    if provider == "deepgram" and deepgram_key:
        try:
            return DeepgramSTT(deepgram_key)
        except ProviderNotConfigured as e:
            log.warning("stt.fallback_to_stub", extra={"data": {"err": str(e)}})
    return StubSTT()
