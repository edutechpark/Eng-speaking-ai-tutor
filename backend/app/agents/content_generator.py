"""Agent 9 — Content Generator (offline batch).

Produces N scenarios for a given (domain, cefr) using Backward Design — the
prompt walks the model: pick a Can-Do appropriate for level → choose a role
and scene that elicit it → list 4-6 key expressions that scaffold the
Can-Do → write a warm opening line in character.

Conservative validation: any scenario that fails the field-level checks
(``validate_scenario``) is silently dropped from the batch — better to ship
3 good ones than 5 with one broken. The caller learns the count from the
returned ``GeneratedBatch.scenarios``.

Model: Opus 4.7 (DEEP) — content quality matters more than latency since
this runs offline and the output is reviewed by a human before promotion.
"""
from __future__ import annotations

import datetime as dt
import logging
import time
from typing import List

from app.contentgen.schema import (
    ContentRequest, GeneratedBatch, GeneratedScenario, validate_request,
    validate_scenario,
)
from app.llm.client import CacheBlock, LLMClient, Message
from app.llm.json_utils import extract_json
from app.llm.models import Tier

log = logging.getLogger("agent.contentgen")

DOMAIN_NAMES = {
    1: "Self-introduction & daily expressions",
    2: "University life & classes",
    3: "Hobbies, interests & peer relationships",
    4: "Travel & situation-centered",
    5: "Career & future plans",
}


_SYSTEM = """You are a curriculum designer producing English role-play scenarios \
for an adult Korean learner. Apply Backward Design: pick the Can-Do FIRST, then \
choose a role/scene that naturally elicits it, then list key expressions.

You will produce {count} scenario(s) for DOMAIN {domain} ({domain_name}) \
at CEFR {cefr}.

Return STRICT JSON only:
{{
  "rationale_en": "<one sentence explaining your Can-Do choices>",
  "scenarios": [
    {{
      "id": "d{domain}_<short_snake_id>",
      "domain": {domain},
      "title": "<짧은 한국어 제목>",
      "cefr_target": "{cefr}",
      "ai_role": "<English role description, e.g. 'Alex, a friendly coworker'>",
      "can_do": "<짧은 한국어 Can-Do 목표 문장>",
      "key_expressions": [
        "<English expression with ___ placeholder>",
        ...at least 4...
      ],
      "opening_line": "<English. The AI's first utterance, natural spoken English>"
    }}
  ]
}}

RULES:
- id MUST start with "d{domain}_" (e.g. "d{domain}_hotel_breakfast").
- Each scenario MUST have at least 4 key_expressions, ideally 5-6.
- key_expressions use "___" as a slot the learner fills in.
- title and can_do are in KOREAN; ai_role, key_expressions, opening_line in ENGLISH.
- opening_line is a single warm sentence ending with a question.
- Vocabulary must match CEFR {cefr} — simple, transferable to daily life.
- Avoid culturally narrow assumptions (avoid US-only references for {domain_name}).
- {hint_block}"""


class ContentGenerator:
    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def generate(self, req: ContentRequest) -> GeneratedBatch:
        problems = validate_request(req)
        if problems:
            raise ValueError(f"invalid request: {'; '.join(problems)}")

        now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
        hint_block = (
            f"Anchor the Can-Do hint: {req.can_do_hint}"
            if req.can_do_hint else "Choose Can-Dos that haven't been covered already."
        )
        system_prompt = _SYSTEM.format(
            count=req.count,
            domain=req.domain,
            domain_name=DOMAIN_NAMES.get(req.domain, ""),
            cefr=req.cefr_target,
            hint_block=hint_block,
        )
        started = time.monotonic()
        resp = await self._llm.complete(
            tier=Tier.DEEP,            # quality > latency, this is offline
            system=[CacheBlock(system_prompt, cache=True)],
            messages=[Message(role="user", content="Generate the batch now.")],
            max_tokens=1500,
            temperature=0.5,
        )
        latency_ms = int((time.monotonic() - started) * 1000)

        data = extract_json(resp.text)
        rationale = ""
        raw_scenarios: list = []
        if isinstance(data, dict):
            rationale = str(data.get("rationale_en", "") or "")
            raw_scenarios = data.get("scenarios", []) or []

        scenarios = self._parse_and_filter(raw_scenarios, expected_domain=req.domain)
        log.info("contentgen.batch", extra={"data": {
            "domain": req.domain, "cefr": req.cefr_target,
            "requested": req.count, "produced": len(scenarios),
            "latency_ms": latency_ms,
        }})
        return GeneratedBatch(
            generated_at_iso=now_iso,
            request=req,
            scenarios=scenarios,
            approved=False,                         # human-review gate
            rationale_en=rationale,
        )

    # ── parse + drop invalid ──────────────────────────────────────────
    def _parse_and_filter(
        self, raw: list, *, expected_domain: int,
    ) -> List[GeneratedScenario]:
        out: List[GeneratedScenario] = []
        seen_ids: set[str] = set()
        for item in raw:
            if not isinstance(item, dict):
                continue
            try:
                scen = GeneratedScenario(
                    id=str(item.get("id", "")),
                    domain=int(item.get("domain", expected_domain)),
                    title=str(item.get("title", "")),
                    cefr_target=str(item.get("cefr_target", "")).upper(),
                    ai_role=str(item.get("ai_role", "")),
                    can_do=str(item.get("can_do", "")),
                    key_expressions=[
                        str(e) for e in (item.get("key_expressions") or []) if e
                    ],
                    opening_line=str(item.get("opening_line", "")),
                )
            except (TypeError, ValueError) as e:
                log.warning("contentgen.coerce_failed",
                            extra={"data": {"err": str(e)}})
                continue
            problems = validate_scenario(scen, expected_domain=expected_domain)
            if problems:
                log.warning("contentgen.scenario_dropped",
                            extra={"data": {"id": scen.id, "problems": problems}})
                continue
            if scen.id in seen_ids:
                log.warning("contentgen.duplicate_id_dropped",
                            extra={"data": {"id": scen.id}})
                continue
            seen_ids.add(scen.id)
            out.append(scen)
        return out
