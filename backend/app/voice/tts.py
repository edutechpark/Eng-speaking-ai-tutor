"""Text-to-speech adapters (Protocol + factory).

``StubTTS`` returns empty audio — the frontend falls back to the browser
``SpeechSynthesis`` API when ``audio`` is empty, keeping the voice loop
testable end-to-end without a paid provider.

``ElevenLabsTTS`` is the production adapter. The SDK is imported lazily
inside ``synthesize`` so this module stays importable in tests/CI without
the ``elevenlabs`` package installed.

Voices: any voice id can be passed; the default ``Rachel`` (a widely-used
clear American voice) is well-suited to adult ESL beginners. Rate is mapped
to ElevenLabs' ``speed`` parameter (range ~0.7 - 1.2 in practice).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional, Protocol

from app.voice.errors import ProviderNotConfigured, ProviderUnavailable

log = logging.getLogger("voice.tts")


@dataclass
class TTSResult:
    audio: bytes          # encoded audio (e.g. mp3/opus); empty -> client TTS fallback
    mime_type: str = "audio/mpeg"


class TTS(Protocol):
    async def synthesize(
        self, text: str, *, rate: float = 1.0, voice: str = "default",
    ) -> TTSResult:
        ...


class StubTTS:
    async def synthesize(
        self, text: str, *, rate: float = 1.0, voice: str = "default",
    ) -> TTSResult:
        return TTSResult(audio=b"", mime_type="audio/mpeg")


class ElevenLabsTTS:
    """ElevenLabs production TTS (REST, returns mp3 bytes).

    We use the non-streaming endpoint for Phase 1: the WS protocol already
    sends one ``audio`` event per turn, so a single byte buffer fits.
    Switch to ``elevenlabs.text_to_speech.stream`` once we update the WS
    contract to chunk audio frames.
    """

    DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"   # Rachel — clear American voice
    DEFAULT_MODEL = "eleven_turbo_v2_5"

    def __init__(
        self,
        api_key: str,
        *,
        default_voice_id: Optional[str] = None,
        model_id: Optional[str] = None,
    ) -> None:
        if not api_key:
            raise ProviderNotConfigured("ELEVENLABS_API_KEY is empty")
        self._api_key = api_key
        self._default_voice = default_voice_id or self.DEFAULT_VOICE_ID
        self._model = model_id or self.DEFAULT_MODEL
        self._client = None

    def _ensure_client(self):
        if self._client is not None:
            return self._client
        try:
            from elevenlabs.client import AsyncElevenLabs  # lazy
        except ImportError as e:               # pragma: no cover - SDK absent
            raise ProviderNotConfigured(
                "elevenlabs not installed; `pip install -e .[voice]`"
            ) from e
        self._client = AsyncElevenLabs(api_key=self._api_key)
        return self._client

    async def synthesize(
        self, text: str, *, rate: float = 1.0, voice: str = "default",
    ) -> TTSResult:
        if not text.strip():
            return TTSResult(audio=b"", mime_type="audio/mpeg")
        client = self._ensure_client()
        voice_id = self._default_voice if voice == "default" else voice
        # Speed clamped to ElevenLabs supported range; beginners prefer ~0.85.
        speed = max(0.7, min(1.2, rate))
        try:
            audio_stream = client.text_to_speech.convert(
                voice_id=voice_id, model_id=self._model, text=text,
                voice_settings={"stability": 0.5, "similarity_boost": 0.75,
                                "speed": speed},
                output_format="mp3_44100_128",
            )
            chunks = bytearray()
            async for chunk in audio_stream:
                if chunk:
                    chunks.extend(chunk)
        except Exception as e:                  # pragma: no cover - real API
            log.warning("elevenlabs.synthesize_failed",
                        extra={"data": {"err": str(e)}})
            raise ProviderUnavailable(f"elevenlabs synthesize failed: {e}") from e
        return TTSResult(audio=bytes(chunks), mime_type="audio/mpeg")


def make_tts(provider: str, *, elevenlabs_key: str = "", azure_key: str = "") -> TTS:
    """Factory — falls back to StubTTS when the requested provider lacks creds."""
    if provider == "elevenlabs" and elevenlabs_key:
        try:
            return ElevenLabsTTS(elevenlabs_key)
        except ProviderNotConfigured as e:
            log.warning("tts.fallback_to_stub", extra={"data": {"err": str(e)}})
    return StubTTS()
