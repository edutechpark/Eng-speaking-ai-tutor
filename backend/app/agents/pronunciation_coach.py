"""Agent 4 — Pronunciation Coach (async / deep-feedback path).

Consumes a PronunciationScore (from Azure Pronunciation Assessment or the
Phase 0 stub) and produces targeted, Korean-L1-aware coaching. The phoneme ->
tip/drill mapping is deterministic (ko_phoneme_kb); an LLM only writes a short
encouraging one-liner so the experience stays warm without being random.
"""
from __future__ import annotations

from typing import List

from app.voice.ko_phoneme_kb import FINAL_CONSONANT_NOTE_KO, lookup
from app.voice.pronunciation import PronunciationScore
from app.feedback.schema import PronunciationFeedback

# Word-level score below this gets a focused drill.
WORD_FOCUS_THRESHOLD = 60.0
PROSODY_NOTE_THRESHOLD = 60.0


class PronunciationCoach:
    """LLM is optional; pass None for fully deterministic, offline coaching."""

    def __init__(self, llm=None) -> None:
        self._llm = llm

    async def coach(
        self, score: PronunciationScore, *, reference_text: str = ""
    ) -> PronunciationFeedback:
        # 1. Map weak phonemes -> deterministic tips + minimal-pair drills.
        pairs: List[str] = []
        word_focus: List[dict] = []
        for ph in score.weak_phonemes:
            tip = lookup(ph)
            if tip is None:
                continue
            pairs.extend(tip.minimal_pairs[:2])

        # 2. Per-word focus for low-scoring words.
        for word, wscore in sorted(score.per_word.items(), key=lambda kv: kv[1]):
            if wscore < WORD_FOCUS_THRESHOLD:
                tip_ko = ""
                # attach the most relevant phoneme tip if we can guess one
                for ph in score.weak_phonemes:
                    t = lookup(ph)
                    if t:
                        tip_ko = t.tip_ko
                        break
                word_focus.append({"word": word, "score": wscore, "tip_ko": tip_ko})

        # 3. Prosody note (Korean final-consonant epenthesis is a common cause).
        prosody_note = FINAL_CONSONANT_NOTE_KO if score.prosody < PROSODY_NOTE_THRESHOLD else ""

        overall = await self._summary(score)
        return PronunciationFeedback(
            weak_phonemes=list(score.weak_phonemes),
            word_focus=word_focus,
            minimal_pairs=_dedupe(pairs),
            prosody_note=prosody_note,
            overall=overall,
        )

    async def _summary(self, score: PronunciationScore) -> str:
        # Deterministic fallback keeps it offline-capable and test-stable.
        fallback = (
            f"발음 정확도 {int(score.accuracy)}점! 아래 표현을 가볍게 따라 읽어보세요 🙂"
        )
        if self._llm is None:
            return fallback
        from app.llm.client import CacheBlock, Message
        from app.llm.models import Tier

        resp = await self._llm.complete(
            tier=Tier.REALTIME,
            system=[CacheBlock(
                "You are a warm pronunciation coach. Write ONE short encouraging "
                "sentence in Korean (no scores breakdown).", cache=True)],
            messages=[Message(role="user", content=(
                f"accuracy={score.accuracy}, fluency={score.fluency}, "
                f"weak={score.weak_phonemes}"))],
            max_tokens=80,
            temperature=0.6,
        )
        return resp.text.strip() or fallback


def _dedupe(items: List[str]) -> List[str]:
    seen, out = set(), []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out
