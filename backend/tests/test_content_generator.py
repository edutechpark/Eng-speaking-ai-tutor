"""Stdlib-only verification of Agent 9 (Content Generator).

Covers:
  Validation — per-scenario gate (id prefix, CEFR, key_expressions count) +
    per-request gate (domain range, count range).
  Agent —
    * DEEP tier routing (content quality > latency since offline).
    * Structured JSON parsed and filtered: scenarios with invalid id prefix /
      missing fields / wrong domain are silently dropped (conservative).
    * Duplicate ids within a batch deduped.
    * Garbage / empty LLM output -> empty list (never crash).
  Loader —
    * Skips files where approved=false.
    * Picks up approved files and yields Scenario dataclasses.
    * merge_into_domains: generated extras append to the right domain,
      static-id collisions are blocked (static wins).
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest import mock

from app.agents.content_generator import ContentGenerator
from app.content.generated_loader import (
    load_approved_scenarios, merge_into_domains,
)
from app.content.schema import Domain, Scenario
from app.contentgen.schema import (
    ContentRequest, GeneratedScenario, MIN_KEY_EXPRESSIONS,
    validate_request, validate_scenario,
)
from app.llm.client import LLMResponse
from app.llm.models import Tier


def _good_scenario(**overrides) -> GeneratedScenario:
    base = dict(
        id="d4_gen_breakfast", domain=4, title="호텔 조식 문의",
        cefr_target="A2", ai_role="Maya, the front-desk agent",
        can_do="조식 시간·위치를 확인하고 알레르기를 알릴 수 있다",
        key_expressions=[
            "What time is breakfast?",
            "Where is it served?",
            "I'm allergic to ___.",
            "Is it included?",
        ],
        opening_line="Good morning! Did you sleep well?",
    )
    base.update(overrides)
    return GeneratedScenario(**base)


# ── Validation ─────────────────────────────────────────────────────────
class ValidationTest(unittest.TestCase):
    def test_good_scenario_has_no_problems(self):
        self.assertEqual(validate_scenario(_good_scenario(), expected_domain=4), [])

    def test_id_prefix_mismatch_flagged(self):
        problems = validate_scenario(_good_scenario(id="d3_oops"), expected_domain=4)
        self.assertTrue(any("prefix" in p for p in problems))

    def test_too_few_key_expressions_flagged(self):
        s = _good_scenario(key_expressions=["only", "two"])
        problems = validate_scenario(s, expected_domain=4)
        self.assertTrue(any(str(MIN_KEY_EXPRESSIONS) in p for p in problems))

    def test_invalid_cefr_flagged(self):
        problems = validate_scenario(_good_scenario(cefr_target="Z9"), expected_domain=4)
        self.assertTrue(any("cefr" in p for p in problems))

    def test_empty_required_fields_flagged(self):
        s = _good_scenario(title="", opening_line="   ")
        problems = validate_scenario(s, expected_domain=4)
        self.assertTrue(any("title" in p for p in problems))
        self.assertTrue(any("opening_line" in p for p in problems))

    def test_request_bounds(self):
        self.assertEqual(validate_request(
            ContentRequest(domain=4, cefr_target="A2", count=3)), [])
        self.assertTrue(validate_request(
            ContentRequest(domain=99, cefr_target="A2", count=3)))
        self.assertTrue(validate_request(
            ContentRequest(domain=4, cefr_target="Z9", count=3)))
        self.assertTrue(validate_request(
            ContentRequest(domain=4, cefr_target="A2", count=99)))


# ── Agent ──────────────────────────────────────────────────────────────
class FakeLLM:
    def __init__(self, text: str = "{}") -> None:
        self.text = text
        self.calls = []

    async def complete(self, *, tier, system, messages, max_tokens=512, temperature=0.6):
        self.calls.append({"tier": tier, "temperature": temperature})
        return LLMResponse(text=self.text, model="fake")


def _llm_payload(scenarios: list, rationale: str = "spiral coverage") -> str:
    return json.dumps({"rationale_en": rationale, "scenarios": scenarios},
                      ensure_ascii=False)


def _raw(**fields) -> dict:
    base = {
        "id": "d4_gen_breakfast", "domain": 4, "title": "호텔 조식 문의",
        "cefr_target": "A2", "ai_role": "Maya, the front-desk agent",
        "can_do": "조식 시간·위치를 확인하고 알레르기를 알릴 수 있다",
        "key_expressions": [
            "What time is breakfast?", "Where is it served?",
            "I'm allergic to ___.", "Is it included?",
        ],
        "opening_line": "Good morning! Did you sleep well?",
    }
    base.update(fields)
    return base


class ContentGeneratorAgentTest(unittest.IsolatedAsyncioTestCase):
    async def test_deep_tier_and_valid_batch(self):
        llm = FakeLLM(_llm_payload([_raw()]))
        batch = await ContentGenerator(llm).generate(
            ContentRequest(domain=4, cefr_target="A2", count=1)
        )
        # AGENTS.md §Agent 9: DEEP for content quality, content is offline batch.
        self.assertEqual(llm.calls[0]["tier"], Tier.DEEP)
        self.assertEqual(len(batch.scenarios), 1)
        self.assertFalse(batch.approved, "must default to approved=false")
        self.assertEqual(batch.rationale_en, "spiral coverage")

    async def test_invalid_scenarios_dropped_silently(self):
        # Three raw scenarios: good, wrong domain, too few expressions.
        llm = FakeLLM(_llm_payload([
            _raw(),
            _raw(id="d4_other", domain=3),                    # domain mismatch
            _raw(id="d4_short",
                 key_expressions=["only", "two", "three"]),    # too few
        ]))
        batch = await ContentGenerator(llm).generate(
            ContentRequest(domain=4, cefr_target="A2", count=3)
        )
        # Only the good one survives; agent never raises on bad scenarios.
        self.assertEqual(len(batch.scenarios), 1)
        self.assertEqual(batch.scenarios[0].id, "d4_gen_breakfast")

    async def test_duplicate_ids_within_batch_deduped(self):
        llm = FakeLLM(_llm_payload([_raw(), _raw()]))   # same id twice
        batch = await ContentGenerator(llm).generate(
            ContentRequest(domain=4, cefr_target="A2", count=2)
        )
        self.assertEqual(len(batch.scenarios), 1)

    async def test_garbage_llm_output_returns_empty_batch(self):
        batch = await ContentGenerator(FakeLLM("not json at all")).generate(
            ContentRequest(domain=4, cefr_target="A2", count=2)
        )
        self.assertEqual(batch.scenarios, [])
        # Still returns a usable batch (approved=false, empty list) — operator
        # can re-run without crashing the pipeline.
        self.assertFalse(batch.approved)

    async def test_invalid_request_raises(self):
        with self.assertRaises(ValueError):
            await ContentGenerator(FakeLLM()).generate(
                ContentRequest(domain=99, cefr_target="A2", count=1)
            )


# ── Loader + registry merge ────────────────────────────────────────────
class LoaderTest(unittest.TestCase):
    """Use a temporary generated/ directory to keep tests hermetic."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._patch = mock.patch(
            "app.content.generated_loader._GENERATED_DIR", self.tmp,
        )
        self._patch.start()

    def tearDown(self):
        self._patch.stop()

    def _write(self, name: str, approved: bool, scenarios: list,
               domain: int = 4):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({
                "generated_at_iso": "2026-06-01T00:00:00Z",
                "approved": approved,
                "rationale_en": "x",
                "request": {"domain": domain, "cefr_target": "A2",
                            "count": len(scenarios),
                            "can_do_hint": "", "id_prefix": ""},
                "scenarios": scenarios,
            }, f)

    def test_unapproved_files_skipped(self):
        self._write("pending.json", approved=False, scenarios=[_raw()])
        self.assertEqual(load_approved_scenarios(), [])

    def test_approved_files_yield_scenarios(self):
        self._write("ok.json", approved=True, scenarios=[_raw()])
        out = load_approved_scenarios()
        self.assertEqual(len(out), 1)
        self.assertIsInstance(out[0], Scenario)
        self.assertEqual(out[0].id, "d4_gen_breakfast")

    def test_malformed_json_does_not_break_others(self):
        # Bad file alongside good one.
        with open(os.path.join(self.tmp, "broken.json"), "w") as f:
            f.write("{not json")
        self._write("good.json", approved=True, scenarios=[_raw()])
        out = load_approved_scenarios()
        self.assertEqual(len(out), 1)

    def test_merge_appends_generated_into_matching_domain(self):
        self._write("ok.json", approved=True,
                    scenarios=[_raw(id="d4_gen_new_scene")])
        static = [Domain(number=4, name="Travel", scenarios=[
            Scenario(id="d4_existing", domain=4, title="T", cefr_target="A2",
                     ai_role="X", can_do="Y", opening_line="hi",
                     key_expressions=["a", "b", "c", "d"]),
        ])]
        merged = merge_into_domains(static)
        d4 = next(d for d in merged if d.number == 4)
        ids = [s.id for s in d4.scenarios]
        self.assertIn("d4_existing", ids)
        self.assertIn("d4_gen_new_scene", ids)

    def test_static_id_wins_on_collision(self):
        # Generated batch tries to use an id the static catalog already owns.
        self._write("collide.json", approved=True,
                    scenarios=[_raw(id="d4_existing")])
        static = [Domain(number=4, name="Travel", scenarios=[
            Scenario(id="d4_existing", domain=4, title="STATIC",
                     cefr_target="A2", ai_role="X", can_do="Y",
                     opening_line="hi", key_expressions=["a", "b", "c", "d"]),
        ])]
        merged = merge_into_domains(static)
        d4 = next(d for d in merged if d.number == 4)
        self.assertEqual(len(d4.scenarios), 1, "static id must not be overridden")
        self.assertEqual(d4.scenarios[0].title, "STATIC")


if __name__ == "__main__":
    unittest.main()
