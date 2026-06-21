"""Pronunciation assessment adapters (Protocol + factory).

Production target: Azure Pronunciation Assessment (accuracy / fluency /
completeness / prosody + phoneme-level scores). The Pronunciation Coach
(Agent 4) consumes ``PronunciationScore`` and maps weak phonemes against
Korean-L1 error rules (/r-l/, /f-p/, /θ-s/, /v-b/, final consonants).

We normalize Azure's IPA-ish phoneme strings into the same ``/x/`` form the
KO L1 KB (``app/voice/ko_phoneme_kb.py``) keys on, so the coach can do
lookups without caring which provider produced the assessment.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Protocol

from app.voice.errors import ProviderNotConfigured, ProviderUnavailable

log = logging.getLogger("voice.pronunciation")


@dataclass
class PronunciationScore:
    accuracy: float      # 0..100
    fluency: float       # 0..100
    completeness: float  # 0..100
    prosody: float       # 0..100
    weak_phonemes: List[str] = field(default_factory=list)
    per_word: Dict[str, float] = field(default_factory=dict)


class PronunciationAssessor(Protocol):
    async def assess(self, audio: bytes, reference_text: str) -> PronunciationScore:
        ...


class StubPronunciation:
    """Returns a plausible score with common Korean-L1 weak phonemes flagged."""

    async def assess(self, audio: bytes, reference_text: str) -> PronunciationScore:
        return PronunciationScore(
            accuracy=78.0, fluency=72.0, completeness=100.0, prosody=70.0,
            weak_phonemes=["/r/", "/θ/"],
            per_word={"really": 52.0, "three": 48.0},
        )


# Azure phoneme labels (their "Phoneme" field) → our KB keys. Azure mostly
# uses ARPAbet-ish symbols; we project the ones our KB covers and ignore
# the rest. Extend as the KB grows.
WEAK_PHONEME_THRESHOLD = 60.0     # phoneme accuracy below this counts as weak
WORD_FOCUS_THRESHOLD = 60.0       # word accuracy below this surfaces in per_word
_AZURE_TO_KB = {
    "r":  "/r/",  "l":  "/l/",
    "th": "/θ/",  "dh": "/ð/",
    "f":  "/f/",  "v":  "/v/",
    "z":  "/z/",  "ae": "/æ/",
}


class AzurePronunciation:
    """Azure Cognitive Services pronunciation assessment.

    The SDK is synchronous, so we run it in a thread to keep our async
    pipeline non-blocking. We request word + phoneme granularity so the
    Pronunciation Coach (Agent 4) can do its L1-aware mapping.
    """

    def __init__(self, key: str, region: str) -> None:
        if not key:
            raise ProviderNotConfigured("AZURE_SPEECH_KEY is empty")
        self._key, self._region = key, region

    async def assess(self, audio: bytes, reference_text: str) -> PronunciationScore:
        if not audio or not reference_text.strip():
            return PronunciationScore(
                accuracy=0, fluency=0, completeness=0, prosody=0,
            )
        try:
            return await asyncio.to_thread(self._assess_sync, audio, reference_text)
        except ProviderNotConfigured:
            raise
        except Exception as e:                  # pragma: no cover - real API
            log.warning("azure_pron.failed", extra={"data": {"err": str(e)}})
            raise ProviderUnavailable(f"azure pronunciation failed: {e}") from e

    # ── Sync work (runs in worker thread) ──────────────────────────────
    def _assess_sync(self, audio: bytes, reference_text: str) -> PronunciationScore:
        try:
            import azure.cognitiveservices.speech as speechsdk  # lazy
        except ImportError as e:                # pragma: no cover - SDK absent
            raise ProviderNotConfigured(
                "azure-cognitiveservices-speech not installed; "
                "`pip install -e .[voice]`"
            ) from e

        speech_config = speechsdk.SpeechConfig(subscription=self._key, region=self._region)
        speech_config.speech_recognition_language = "en-US"

        # Push the audio buffer into a stream the SDK can read.
        stream = speechsdk.audio.PushAudioInputStream()
        stream.write(audio)
        stream.close()
        audio_config = speechsdk.audio.AudioConfig(stream=stream)

        recognizer = speechsdk.SpeechRecognizer(
            speech_config=speech_config, audio_config=audio_config,
        )
        pron_config = speechsdk.PronunciationAssessmentConfig(
            reference_text=reference_text,
            grading_system=speechsdk.PronunciationAssessmentGradingSystem.HundredMark,
            granularity=speechsdk.PronunciationAssessmentGranularity.Phoneme,
            enable_miscue=True,
        )
        pron_config.enable_prosody_assessment()
        pron_config.apply_to(recognizer)

        result = recognizer.recognize_once()
        if result.reason != speechsdk.ResultReason.RecognizedSpeech:
            return PronunciationScore(
                accuracy=0, fluency=0, completeness=0, prosody=0,
            )
        raw = result.properties.get(
            speechsdk.PropertyId.SpeechServiceResponse_JsonResult,
        ) or "{}"
        return _parse_azure_json(raw)


def _parse_azure_json(raw: str) -> PronunciationScore:
    """Map Azure's NBest[0].PronunciationAssessment + Words → our score type."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return PronunciationScore(accuracy=0, fluency=0, completeness=0, prosody=0)

    nbest = (data.get("NBest") or [{}])[0]
    pa = nbest.get("PronunciationAssessment", {})
    accuracy = float(pa.get("AccuracyScore", 0))
    fluency = float(pa.get("FluencyScore", 0))
    completeness = float(pa.get("CompletenessScore", 0))
    prosody = float(pa.get("ProsodyScore", 0))

    per_word: Dict[str, float] = {}
    weak_phonemes: List[str] = []
    seen_weak: set[str] = set()

    for w in nbest.get("Words", []):
        wname = str(w.get("Word", "")).strip()
        wscore = float((w.get("PronunciationAssessment") or {}).get("AccuracyScore", 0))
        if wname and wscore < WORD_FOCUS_THRESHOLD:
            per_word[wname] = wscore
        for ph in w.get("Phonemes", []):
            label = str(ph.get("Phoneme", "")).lower()
            pscore = float((ph.get("PronunciationAssessment") or {}).get("AccuracyScore", 0))
            kb_key = _AZURE_TO_KB.get(label)
            if kb_key and pscore < WEAK_PHONEME_THRESHOLD and kb_key not in seen_weak:
                seen_weak.add(kb_key)
                weak_phonemes.append(kb_key)

    return PronunciationScore(
        accuracy=accuracy, fluency=fluency,
        completeness=completeness, prosody=prosody,
        weak_phonemes=weak_phonemes, per_word=per_word,
    )


def make_pronunciation(
    provider: str, *, azure_key: str = "", azure_region: str = "",
) -> PronunciationAssessor:
    """Factory — falls back to StubPronunciation when credentials are missing."""
    if provider == "azure" and azure_key:
        try:
            return AzurePronunciation(azure_key, azure_region)
        except ProviderNotConfigured as e:
            log.warning("pron.fallback_to_stub", extra={"data": {"err": str(e)}})
    return StubPronunciation()
