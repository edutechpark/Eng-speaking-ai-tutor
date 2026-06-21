"""Stdlib-only verification of the diagnostic placement flow.

Covers:
  - Probe progression: first/next/done.
  - CEFREstimate parsing (DEEP tier, structured output, fence-tolerant).
  - Defaults & coercion for invalid CEFR strings.
  - InMemoryPlacementStore: idempotent re-answer, finalize-then-add error.
  - Unified scenario registry includes domains ① and ②.
"""
from __future__ import annotations

import json
import unittest

from app.agents.diagnostic import Diagnostic
from app.content.registry import ALL_SCENARIOS, DOMAINS
from app.diagnostic.probes import PROBES
from app.diagnostic.schema import ProbeResponse
from app.diagnostic.store import InMemoryPlacementStore
from app.llm.client import LLMResponse
from app.llm.models import Tier


class FakeLLM:
    def __init__(self, text: str = "{}") -> None:
        self.text = text
        self.calls = []

    async def complete(self, *, tier, system, messages, max_tokens=512, temperature=0.6):
        self.calls.append({"tier": tier, "temperature": temperature})
        return LLMResponse(text=self.text, model="fake")


class DiagnosticAgentTest(unittest.IsolatedAsyncioTestCase):
    def test_first_and_next_progression(self):
        d = Diagnostic(FakeLLM())
        first = d.first_probe()
        self.assertEqual(first.id, PROBES[0].id)
        # answer the first three -> next should be the fourth
        nxt = d.next_probe([PROBES[0].id, PROBES[1].id, PROBES[2].id])
        self.assertIsNotNone(nxt)
        self.assertEqual(nxt.id, PROBES[3].id)
        # answer them all -> done
        done = d.next_probe([p.id for p in PROBES])
        self.assertIsNone(done)

    async def test_estimate_uses_deep_tier_and_parses(self):
        llm = FakeLLM(json.dumps({
            "cefr_overall": "A2",
            "skills": {"vocab": "A2", "grammar": "A1", "fluency": "A2", "pronunciation": "B1"},
            "strengths": ["일상 어휘 사용 적극적"],
            "weaknesses": ["과거시제 일관성"],
            "rationale_ko": "과거형 사용에 흔들림이 보이나 표현 시도 활발.",
        }))
        responses = [
            ProbeResponse(probe_id=PROBES[0].id, text="My name is Jisoo, I work in finance."),
            ProbeResponse(probe_id=PROBES[1].id, text="I wake up at 7 and drink coffee."),
        ]
        est = await Diagnostic(llm).estimate(responses)
        # Placement runs on DEEP tier (Opus) per AGENTS.md §Agent 2 — accuracy > latency.
        self.assertEqual(llm.calls[0]["tier"], Tier.DEEP)
        # Low temperature for consistent grading.
        self.assertLessEqual(llm.calls[0]["temperature"], 0.2)
        self.assertEqual(est.cefr_overall, "A2")
        self.assertEqual(est.skills["pronunciation"], "B1")
        self.assertIn("일상 어휘 사용 적극적", est.strengths)
        self.assertTrue(est.rationale_ko)

    async def test_estimate_coerces_invalid_cefr_to_default(self):
        llm = FakeLLM(json.dumps({"cefr_overall": "Z9", "skills": {"vocab": "B7"}}))
        est = await Diagnostic(llm).estimate([])
        self.assertEqual(est.cefr_overall, "A1")              # default
        self.assertEqual(est.skills["vocab"], "A1")            # falls back to overall

    async def test_estimate_tolerates_fenced_json(self):
        llm = FakeLLM(
            "Sure.\n```json\n"
            + json.dumps({"cefr_overall": "B1", "skills": {}}) + "\n```"
        )
        est = await Diagnostic(llm).estimate([])
        self.assertEqual(est.cefr_overall, "B1")

    async def test_estimate_degrades_on_garbage(self):
        est = await Diagnostic(FakeLLM("not json at all")).estimate([])
        self.assertEqual(est.cefr_overall, "A1")               # safe default


class PlacementStoreTest(unittest.TestCase):
    def test_idempotent_response_replace(self):
        store = InMemoryPlacementStore()
        s = store.create()
        store.add_response(s.id, ProbeResponse(probe_id="p1_intro", text="first"))
        store.add_response(s.id, ProbeResponse(probe_id="p1_intro", text="second"))
        s = store.get(s.id)
        self.assertEqual(len(s.responses), 1)
        self.assertEqual(s.responses[0].text, "second")

    def test_cannot_add_after_finalize(self):
        store = InMemoryPlacementStore()
        s = store.create()
        store.finalize(s.id)
        with self.assertRaises(ValueError):
            store.add_response(s.id, ProbeResponse(probe_id="p1_intro", text="x"))


class ScenarioRegistryTest(unittest.TestCase):
    def test_registry_includes_all_five_domains(self):
        domains = {d.number for d in DOMAINS}
        self.assertEqual(domains, {1, 2, 3, 4, 5})
        # spot-check one id from each domain
        for sid in (
            "d1_first_meeting", "d2_office_hours", "d3_hobby_talk",
            "d4_hotel_checkin", "d5_job_interview",
        ):
            self.assertIn(sid, ALL_SCENARIOS, f"{sid} missing from registry")

    def test_scenario_invariants(self):
        for s in ALL_SCENARIOS.values():
            self.assertTrue(s.opening_line, f"{s.id} missing opening_line")
            self.assertTrue(s.key_expressions, f"{s.id} has no key_expressions")
            self.assertGreaterEqual(
                len(s.key_expressions), 4,
                f"{s.id} needs >=4 key_expressions for meaningful SRS coverage",
            )
            self.assertIn(s.cefr_target, {"A1", "A2", "B1", "B2", "C1", "C2"})
            self.assertTrue(s.can_do, f"{s.id} missing Can-Do goal")
            # id prefix must match its domain number — guards against copy-paste mistakes.
            self.assertTrue(
                s.id.startswith(f"d{s.domain}_"),
                f"{s.id} id prefix doesn't match its domain {s.domain}",
            )

    def test_scenario_ids_unique_across_registry(self):
        all_ids = [s.id for d in DOMAINS for s in d.scenarios]
        self.assertEqual(len(all_ids), len(set(all_ids)), "duplicate scenario ids")

    def test_each_domain_covers_a1_or_a2_entry_level(self):
        """Pedagogy: every domain needs a beginner on-ramp so a placed-A1
        learner is never blocked from any domain (Andragogy + low-anxiety)."""
        for d in DOMAINS:
            levels = {s.cefr_target for s in d.scenarios}
            self.assertTrue(
                levels & {"A1", "A2"},
                f"domain {d.number} ({d.name}) has no A1/A2 entry scenario",
            )


if __name__ == "__main__":
    unittest.main()
