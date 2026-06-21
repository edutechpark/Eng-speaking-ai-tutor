"""Korean-L1 pronunciation error knowledge base.

Deterministic, expert-authored mapping of phonemes Korean speakers commonly
struggle with -> a concrete articulation tip (Korean) + minimal-pair drills.
Keeping this rule-based (not LLM-generated) makes coaching consistent and
testable; the LLM only adds a friendly summary on top.

Keys match the phoneme symbols the pronunciation assessor emits (e.g. "/r/").
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class PhonemeTip:
    tip_ko: str
    minimal_pairs: List[str]


KO_PHONEME_TIPS: Dict[str, PhonemeTip] = {
    "/r/": PhonemeTip(
        tip_ko="혀끝을 입천장 어디에도 닿지 않게 살짝 말아 올리세요. 한국어 'ㄹ'과 다릅니다.",
        minimal_pairs=["rice / lice", "right / light", "road / load"],
    ),
    "/l/": PhonemeTip(
        tip_ko="혀끝을 윗니 뒤 잇몸에 딱 붙였다 떼세요.",
        minimal_pairs=["light / right", "glass / grass", "collect / correct"],
    ),
    "/θ/": PhonemeTip(
        tip_ko="혀끝을 윗니와 아랫니 사이에 살짝 물고 바람을 내보내세요 (무성음).",
        minimal_pairs=["think / sink", "three / tree", "thank / sank"],
    ),
    "/ð/": PhonemeTip(
        tip_ko="혀끝을 이 사이에 두고 성대를 울리세요 (유성음).",
        minimal_pairs=["they / day", "this / dis", "breathe / breeze"],
    ),
    "/f/": PhonemeTip(
        tip_ko="윗니로 아랫입술을 살짝 물고 바람을 내보내세요. 'ㅍ'가 아닙니다.",
        minimal_pairs=["fan / pan", "coffee / copy", "fine / pine"],
    ),
    "/v/": PhonemeTip(
        tip_ko="윗니로 아랫입술을 물되 성대를 울리세요. 'ㅂ'가 아닙니다.",
        minimal_pairs=["vote / boat", "very / berry", "vest / best"],
    ),
    "/z/": PhonemeTip(
        tip_ko="'ㅈ'가 아니라 혀를 떨지 않고 성대를 울리는 마찰음입니다.",
        minimal_pairs=["zoo / Sue", "buzz / bus", "zip / sip"],
    ),
    "/æ/": PhonemeTip(
        tip_ko="입을 옆으로 더 벌려 'ㅐ'와 'ㅏ' 중간 소리를 내세요.",
        minimal_pairs=["bad / bed", "man / men", "cat / cut"],
    ),
}

# Generic note for final consonants — Korean speakers tend to add a vowel
# (e.g. "good" -> "구드"). Triggered when prosody/word scores flag it.
FINAL_CONSONANT_NOTE_KO = (
    "단어 끝 자음 뒤에 '으' 모음을 붙이지 마세요. "
    "예: good를 '구드'가 아니라 받침처럼 'good'로 끝맺으세요."
)


def lookup(phoneme: str) -> PhonemeTip | None:
    return KO_PHONEME_TIPS.get(phoneme)
