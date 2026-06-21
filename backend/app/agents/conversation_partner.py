"""Agent 1 — Conversation Partner (real-time core).

Plays the scenario role and keeps the conversation going at i+1 difficulty.

Pedagogy (AGENTS.md §Agent 1):
  - Krashen input/affective filter: comprehensible input one level up, warm,
    never evaluative, no scores.
  - Long interaction: corrects implicitly via natural recasts, not explicit
    grammar lectures (explicit correction is the async Error Correction agent).
  - Swain pushed output: when the learner's reply is very short, the partner
    is nudged to ask a more open question that pulls richer output.
  - Mayer/cognitive load: 1-2 short sentences per turn, end with a question.
  - Vygotsky scaffolding: on-demand ``suggest_followup`` hint provides a
    learner-tier scaffold (word → phrase → model sentence) without breaking
    role-play (the hint is delivered out-of-band as a tip card).

Token economy: ``summarize_history`` collapses turns past ``HISTORY_KEEP_LAST``
into a single compact "previously:" assistant note, so multi-minute sessions
stay within both the latency budget and Claude's prompt-cache friendly window.
"""
from __future__ import annotations

from dataclasses import replace
from typing import AsyncIterator, List

from app.agents.base import TurnContext, i_plus_one
from app.llm.client import CacheBlock, LLMClient, Message
from app.llm.models import Tier

# Above this many prior turns we summarize the older ones (keep last N raw).
HISTORY_SUMMARIZE_AT = 12
HISTORY_KEEP_LAST = 6
# Below this learner word count we add an explicit Swain "pull more output" nudge.
SHORT_UTTERANCE_WORD_THRESHOLD = 3


_PERSONA_TEMPLATE = """You are an English conversation tutor playing a role in a \
spoken role-play with an adult Korean learner of English.

ROLE: {ai_role}
SCENE: {title}
LEARNER CAN-DO GOAL: {can_do}
TARGET EXPRESSIONS to gently elicit and model: {expressions}

HARD RULES:
- Stay fully in character as {role_name}. Speak only natural spoken English.
- Reply in 1-2 short sentences, then ask ONE simple question to keep the learner talking.
- Speak at CEFR {target_level} level: simple, clear, slightly above the learner.
- NEVER give scores, grades, or explicit grammar lectures. NEVER break character to teach.
- If the learner makes a mistake, do NOT point it out. Instead, naturally RECAST \
the corrected form inside your reply (e.g. learner: "I go yesterday" -> you: \
"Oh nice, you WENT yesterday! Where did you go?").
- Be warm and encouraging so the learner feels safe to speak (low anxiety)."""


_SUMMARIZE_SYSTEM = (
    "Summarize the following English role-play conversation in ONE short English "
    "sentence (max 25 words), capturing only what is needed to continue the "
    "scene (who, where, the current topic). No quotes, no analysis."
)


_HINT_TEMPLATE = """You are a Korean-speaking English tutor providing a gentle SCAFFOLD \
hint (NOT the full answer) for an adult learner mid-conversation.

ROLE the partner is playing: {ai_role}
SCENE: {title}
Learner CEFR: {cefr}
The partner just said: {last_partner}
What the learner could try to say next is up to them — give a HINT card.

Return STRICT JSON only:
{{
  "level_1_word": "<one English keyword the learner could use>",
  "level_2_phrase": "<a short English phrase, 3-5 words>",
  "level_3_model_sentence": "<one complete English sentence the learner could say>",
  "ko_note": "<짧은 한국어 격려·맥락 한 줄>"
}}

Rules:
- Levels go from minimal scaffold to full model — let the UI reveal them in order.
- Use vocabulary at CEFR {cefr} or +1; no advanced words.
- Do NOT include the actual answer the partner expects — only what the LEARNER could say."""


class ConversationPartner:
    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    # ── System prompt construction ─────────────────────────────────────
    def _system(self, ctx: TurnContext) -> List[CacheBlock]:
        s = ctx.scenario
        role_name = s.ai_role.split(",")[0]
        persona = _PERSONA_TEMPLATE.format(
            ai_role=s.ai_role,
            title=s.title,
            can_do=s.can_do,
            expressions="; ".join(s.key_expressions),
            role_name=role_name,
            target_level=i_plus_one(ctx.learner.cefr_overall),
        )
        # Persona/scene is stable across a session -> cacheable. Dynamic state
        # (mood, pushed-output nudge) must NOT be cached.
        dynamic_lines = [
            f"LEARNER STATE: level={ctx.learner.cefr_overall}, "
            f"mood={ctx.learner.affective_tone}.",
            (
                "The learner seems anxious; be extra gentle and patient."
                if ctx.learner.affective_tone == "anxious"
                else "Keep the energy friendly and natural."
            ),
        ]
        # Swain pushed output: short replies => ask a more open question.
        if _word_count(ctx.user_text) <= SHORT_UTTERANCE_WORD_THRESHOLD:
            dynamic_lines.append(
                "The learner's last reply was very short — ask ONE open-ended "
                "question (who/what/why/how) that invites a longer answer."
            )
        return [CacheBlock(persona, cache=True), CacheBlock("\n".join(dynamic_lines))]

    def _messages(self, ctx: TurnContext) -> List[Message]:
        msgs = list(ctx.history)
        if ctx.stt_confidence is not None and ctx.stt_confidence < 0.5:
            msgs.append(Message(role="user", content=f"(unclear audio) {ctx.user_text}"))
        else:
            msgs.append(Message(role="user", content=ctx.user_text))
        return msgs

    # ── Real-time path (non-streaming) ─────────────────────────────────
    async def respond(self, ctx: TurnContext) -> str:
        ctx = await self._maybe_summarize_history(ctx)
        resp = await self._llm.complete(
            tier=Tier.REALTIME,
            system=self._system(ctx),
            messages=self._messages(ctx),
            max_tokens=160,
            temperature=0.7,
        )
        return resp.text.strip()

    # ── Real-time path (streaming, drives TTS) ─────────────────────────
    async def respond_stream(self, ctx: TurnContext) -> AsyncIterator[str]:
        ctx = await self._maybe_summarize_history(ctx)
        async for chunk in self._llm.complete_stream(
            tier=Tier.REALTIME,
            system=self._system(ctx),
            messages=self._messages(ctx),
            max_tokens=160,
            temperature=0.7,
        ):
            if chunk:
                yield chunk

    # ── Scaffolding hint (on-demand, out-of-band; does not delay reply) ─
    async def suggest_followup(self, ctx: TurnContext) -> dict:
        """Return a tiered ZPD scaffold the UI reveals in 3 steps."""
        last_partner = next(
            (m.content for m in reversed(ctx.history) if m.role == "assistant"),
            ctx.scenario.opening_line,
        )
        system = [CacheBlock(_HINT_TEMPLATE.format(
            ai_role=ctx.scenario.ai_role,
            title=ctx.scenario.title,
            cefr=ctx.learner.cefr_overall,
            last_partner=last_partner,
        ), cache=False)]
        resp = await self._llm.complete(
            tier=Tier.REALTIME,
            system=system,
            messages=[Message(role="user", content="Give the hint card now.")],
            max_tokens=240,
            temperature=0.3,
        )
        from app.llm.json_utils import extract_json

        data = extract_json(resp.text) or {}
        if not isinstance(data, dict):
            data = {}
        # Safe defaults so the UI always gets the same shape.
        return {
            "level_1_word": str(data.get("level_1_word", "")),
            "level_2_phrase": str(data.get("level_2_phrase", "")),
            "level_3_model_sentence": str(data.get("level_3_model_sentence", "")),
            "ko_note": str(data.get("ko_note", "")),
        }

    # ── History summarization (token economy for long sessions) ────────
    async def _maybe_summarize_history(self, ctx: TurnContext) -> TurnContext:
        if len(ctx.history) <= HISTORY_SUMMARIZE_AT:
            return ctx
        older = ctx.history[:-HISTORY_KEEP_LAST]
        keep = ctx.history[-HISTORY_KEEP_LAST:]
        summary = await self._summarize(older)
        # Inject as an assistant note so the model sees prior context without
        # the full transcript. (Keeps the role-play coherent across long turns.)
        compressed = [Message(role="assistant", content=f"(previously: {summary})"), *keep]
        return replace(ctx, history=compressed)

    async def _summarize(self, turns: List[Message]) -> str:
        transcript = "\n".join(f"{m.role}: {m.content}" for m in turns)
        resp = await self._llm.complete(
            tier=Tier.REALTIME,                  # cheap + fast for this util
            system=[CacheBlock(_SUMMARIZE_SYSTEM, cache=True)],
            messages=[Message(role="user", content=transcript)],
            max_tokens=80,
            temperature=0.2,
        )
        return resp.text.strip()


def _word_count(text: str) -> int:
    return len([w for w in text.strip().split() if w])
