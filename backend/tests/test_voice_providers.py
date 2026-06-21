"""Stdlib-only verification of voice provider adapters.

We can't call real Deepgram/Azure/ElevenLabs here (no keys, no SDKs in CI's
base image), so these tests cover the wiring boundary:

  - Modules import without the provider SDKs installed.
  - Factories fall back to Stub when creds are missing.
  - Factories return the real adapter type when creds are present (verified
    by class, not by call).
  - Construction with empty key raises ProviderNotConfigured.
  - Azure JSON parser maps the documented Azure response shape to our
    PronunciationScore correctly (no SDK required — pure dict parsing).
  - Empty audio / empty text short-circuit without touching the provider.

The actual API integration is covered by manual smoke + the live eval
workflow once keys are wired (see CONTRIBUTING.md "Model upgrades").
"""
from __future__ import annotations

import json
import unittest

from app.voice.errors import ProviderNotConfigured
from app.voice.pronunciation import (
    AzurePronunciation, StubPronunciation, _parse_azure_json,
    make_pronunciation,
)
from app.voice.stt import DeepgramSTT, StubSTT, make_stt
from app.voice.tts import ElevenLabsTTS, StubTTS, make_tts


# ── Factory routing (Stub fallback semantics) ─────────────────────────
class FactoryRoutingTest(unittest.TestCase):
    def test_stt_provider_unset_returns_stub(self):
        self.assertIsInstance(make_stt(provider="stub"), StubSTT)
        # Even with the wrong provider name, fall back rather than crash.
        self.assertIsInstance(make_stt(provider="garbage"), StubSTT)

    def test_stt_deepgram_without_key_falls_back_to_stub(self):
        self.assertIsInstance(make_stt(provider="deepgram", deepgram_key=""),
                              StubSTT)

    def test_stt_deepgram_with_key_returns_real_adapter(self):
        # We don't call .transcribe(); just verify the factory wires correctly.
        adapter = make_stt(provider="deepgram", deepgram_key="dg-key")
        self.assertIsInstance(adapter, DeepgramSTT)

    def test_tts_elevenlabs_without_key_falls_back(self):
        self.assertIsInstance(make_tts(provider="elevenlabs", elevenlabs_key=""),
                              StubTTS)

    def test_tts_elevenlabs_with_key_returns_real_adapter(self):
        adapter = make_tts(provider="elevenlabs", elevenlabs_key="el-key")
        self.assertIsInstance(adapter, ElevenLabsTTS)

    def test_pronunciation_azure_with_key_returns_real_adapter(self):
        adapter = make_pronunciation(
            provider="azure", azure_key="az-key", azure_region="koreacentral",
        )
        self.assertIsInstance(adapter, AzurePronunciation)

    def test_pronunciation_azure_without_key_falls_back(self):
        self.assertIsInstance(
            make_pronunciation(provider="azure", azure_key=""),
            StubPronunciation,
        )


# ── Construction guards ────────────────────────────────────────────────
class ConstructionGuardTest(unittest.TestCase):
    def test_deepgram_rejects_empty_key(self):
        with self.assertRaises(ProviderNotConfigured):
            DeepgramSTT(api_key="")

    def test_elevenlabs_rejects_empty_key(self):
        with self.assertRaises(ProviderNotConfigured):
            ElevenLabsTTS(api_key="")

    def test_azure_rejects_empty_key(self):
        with self.assertRaises(ProviderNotConfigured):
            AzurePronunciation(key="", region="koreacentral")


# ── Short-circuits (no provider call needed) ───────────────────────────
class ShortCircuitTest(unittest.IsolatedAsyncioTestCase):
    async def test_deepgram_empty_audio_returns_empty_result(self):
        # Empty audio short-circuits BEFORE the SDK lookup -> no ImportError
        # even when deepgram-sdk isn't installed.
        out = await DeepgramSTT(api_key="dg-key").transcribe(b"")
        self.assertEqual(out.text, "")
        self.assertEqual(out.confidence, 0.0)

    async def test_elevenlabs_empty_text_returns_empty_audio(self):
        out = await ElevenLabsTTS(api_key="el-key").synthesize("   ")
        self.assertEqual(out.audio, b"")

    async def test_azure_empty_audio_returns_zero_score(self):
        out = await AzurePronunciation(key="k", region="r").assess(b"", "hello")
        self.assertEqual(out.accuracy, 0)
        self.assertEqual(out.weak_phonemes, [])

    async def test_azure_empty_reference_returns_zero_score(self):
        out = await AzurePronunciation(key="k", region="r").assess(b"audio", "   ")
        self.assertEqual(out.accuracy, 0)


# ── Azure JSON parser (no SDK / no network) ────────────────────────────
class AzureJsonParserTest(unittest.TestCase):
    """Verifies the documented Azure response shape maps to our score type.

    See https://learn.microsoft.com/en-us/azure/ai-services/speech-service/
        how-to-pronunciation-assessment#get-pronunciation-assessment-results
    """

    SAMPLE = {
        "NBest": [{
            "PronunciationAssessment": {
                "AccuracyScore": 72, "FluencyScore": 80,
                "CompletenessScore": 100, "ProsodyScore": 55,
            },
            "Words": [
                {"Word": "really",
                 "PronunciationAssessment": {"AccuracyScore": 42},
                 "Phonemes": [
                     {"Phoneme": "r",
                      "PronunciationAssessment": {"AccuracyScore": 30}},
                     {"Phoneme": "iy",   # not in KB map, ignored
                      "PronunciationAssessment": {"AccuracyScore": 80}},
                 ]},
                {"Word": "think",
                 "PronunciationAssessment": {"AccuracyScore": 50},
                 "Phonemes": [
                     {"Phoneme": "th",
                      "PronunciationAssessment": {"AccuracyScore": 35}},
                 ]},
                {"Word": "Hello",   # high-scoring; should NOT appear in per_word
                 "PronunciationAssessment": {"AccuracyScore": 95},
                 "Phonemes": []},
            ],
        }],
    }

    def test_top_line_scores_extracted(self):
        score = _parse_azure_json(json.dumps(self.SAMPLE))
        self.assertEqual(score.accuracy, 72)
        self.assertEqual(score.fluency, 80)
        self.assertEqual(score.completeness, 100)
        self.assertEqual(score.prosody, 55)

    def test_weak_phonemes_normalized_to_kb_keys(self):
        score = _parse_azure_json(json.dumps(self.SAMPLE))
        # "r" -> "/r/", "th" -> "/θ/"; "iy" isn't in the map and is ignored.
        self.assertIn("/r/", score.weak_phonemes)
        self.assertIn("/θ/", score.weak_phonemes)
        self.assertNotIn("iy", " ".join(score.weak_phonemes))

    def test_per_word_only_includes_below_threshold(self):
        score = _parse_azure_json(json.dumps(self.SAMPLE))
        self.assertIn("really", score.per_word)
        self.assertIn("think", score.per_word)
        self.assertNotIn("Hello", score.per_word,
                         "high-scoring word must not surface in per_word")

    def test_malformed_json_returns_zero_score(self):
        score = _parse_azure_json("not json at all")
        self.assertEqual(score.accuracy, 0)
        self.assertEqual(score.weak_phonemes, [])

    def test_no_nbest_returns_zero_score(self):
        score = _parse_azure_json(json.dumps({"NBest": []}))
        self.assertEqual(score.accuracy, 0)


if __name__ == "__main__":
    unittest.main()
