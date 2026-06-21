"""WebSocket voice-turn endpoint — Phase 0 PoC + Phase 1 deep-feedback push.

Protocol (one turn):
  client -> { "type": "config", "scenario_id", "cefr_overall",
              "affective_tone", "token"?: "<JWT>" }
  client -> binary audio frames ...
  client -> { "type": "end" }
  server -> { "type": "transcript", "text", "confidence" }
  server -> { "type": "reply.delta", "text": "<chunk>" }       (1..N)
  server -> { "type": "reply.done", "text", "async_jobs", "used_expressions" }
  server -> { "type": "audio", "mime", "b64" }                # empty -> browser TTS
  server -> { "type": "feedback", "feedback": {...} }         # AFTER reply

Latency contract: ``reply.*`` and ``audio`` are sent on the real-time path
(< 1.2s target). ``feedback`` is computed AFTER, so it never delays speech.

Auth: browsers don't reliably forward Authorization on WS handshakes, so
the JWT (if any) is passed in the first ``config`` message. Missing /
invalid -> falls back to ``"anon"`` (same behavior as REST endpoints).
"""
from __future__ import annotations

import asyncio
import base64
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.agents.base import LearnerProfile, TurnContext
from app.auth.dependency import ANON_LEARNER_ID, _learner_id_from_header
from app.content.registry import ALL_SCENARIOS as SCENARIOS
from app.deps import (
    get_feedback_runner, get_orchestrator, get_pronunciation,
    get_srs_agent, get_stt, get_tts,
)
from app.logging_conf import new_trace_id

router = APIRouter(tags=["voice"])


def _learner_id_from_token(token: str) -> str:
    """Resolve a raw JWT (no ``Bearer `` prefix) to a learner_id; ``anon`` on miss."""
    if not token:
        return ANON_LEARNER_ID
    return _learner_id_from_header(f"Bearer {token}") or ANON_LEARNER_ID


@router.websocket("/ws/voice")
async def voice_turn(ws: WebSocket) -> None:
    await ws.accept()
    audio = bytearray()
    cfg = {"scenario_id": "d1_first_meeting", "cefr_overall": "A1",
           "affective_tone": "ok", "token": ""}
    try:
        while True:
            msg = await ws.receive()
            if msg.get("bytes") is not None:
                audio.extend(msg["bytes"])
                continue
            data = msg.get("text")
            if data is None:
                continue
            evt = json.loads(data)
            if evt.get("type") == "config":
                cfg.update({k: evt[k] for k in cfg if k in evt})
            elif evt.get("type") == "end":
                await _handle_turn(ws, bytes(audio), cfg)
                audio.clear()
    except WebSocketDisconnect:
        return


async def _handle_turn(ws: WebSocket, audio: bytes, cfg: dict) -> None:
    new_trace_id()
    scenario = SCENARIOS.get(cfg["scenario_id"])
    if scenario is None:
        await ws.send_json({"type": "error", "detail": "unknown scenario"})
        return
    learner_id = _learner_id_from_token(cfg.get("token", ""))

    # 1. STT + pronunciation assessment in parallel — both consume the same audio
    #    and neither depends on the other. The reply only needs the transcript.
    stt_task = asyncio.create_task(get_stt().transcribe(audio))
    pron_task = asyncio.create_task(
        get_pronunciation().assess(audio, reference_text="")
    )
    stt_result = await stt_task
    await ws.send_json(
        {"type": "transcript", "text": stt_result.text, "confidence": stt_result.confidence}
    )

    # 2. Orchestrate the spoken reply — STREAMED so the client can pipe each
    #    delta into TTS as it arrives (drives the < 1.2s perceived-latency
    #    budget). The terminal ``reply.done`` event carries jobs/used.
    ctx = TurnContext(
        learner=LearnerProfile(
            id=learner_id, cefr_overall=cfg["cefr_overall"],
            affective_tone=cfg["affective_tone"],
        ),
        scenario=scenario,
        user_text=stt_result.text,
        stt_confidence=stt_result.confidence,
    )
    result = None
    async for kind, payload in get_orchestrator().handle_turn_stream(ctx):
        if kind == "delta":
            await ws.send_json({"type": "reply.delta", "text": payload})
        else:  # "result"
            result = payload
            await ws.send_json({
                "type": "reply.done",
                "text": result.reply_text,
                "async_jobs": result.async_jobs,
                "used_expressions": result.used_expressions,
            })
    assert result is not None  # handle_turn_stream always emits a terminal 'result'

    # Persist used target expressions to the SRS queue (idempotent).
    if result.used_expressions:
        get_srs_agent().enqueue_used(
            learner_id, result.used_expressions, scenario.id,
        )

    # 3. TTS (stub returns empty -> client falls back to browser SpeechSynthesis).
    tts = await get_tts().synthesize(result.reply_text)
    await ws.send_json({
        "type": "audio",
        "mime": tts.mime_type,
        "b64": base64.b64encode(tts.audio).decode() if tts.audio else "",
    })

    # 4. Deep feedback — runs AFTER the spoken reply so it cannot raise turn
    #    latency. Pronunciation was assessed in parallel above; feed it in.
    try:
        pron_score = await pron_task
    except Exception:
        pron_score = None
    bundle = await get_feedback_runner().run(
        ctx,
        used_expressions=result.used_expressions,
        pronunciation_score=pron_score,
    )
    await ws.send_json({"type": "feedback", "feedback": bundle.to_dict()})


# (SRS enqueue happens above, BEFORE feedback is computed, so the next
#  /api/curriculum/next request already sees the updated due_count.)
