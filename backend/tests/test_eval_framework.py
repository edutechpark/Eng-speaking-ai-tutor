"""Stdlib-only verification of the eval framework + golden suite.

Two layers:
  Framework tests — exercise assertion kinds, path walking, replay LLM,
    case adapters, and the runner's aggregation.
  Golden suite smoke — replay every shipped golden case and require all to
    pass. This is the "eval-of-the-eval" — a single failure here means a
    golden case drifted or an agent regressed against captured output.
"""
from __future__ import annotations

import json
import unittest

from app.eval.adapters import ADAPTERS
from app.eval.assertions import evaluate
from app.eval.golden import ALL_CASES, by_agent, by_tag
from app.eval.runner import EvalRunner, _ReplayLLM
from app.eval.schema import Assertion, EvalCase, Mode


# ── Assertion behavior ─────────────────────────────────────────────────
class AssertionTest(unittest.TestCase):
    def test_in_set_passes(self):
        spec = Assertion("in_set", "cefr", expected=["A1", "A2"])
        self.assertTrue(evaluate(spec, {"cefr": "A2"}).passed)
        self.assertFalse(evaluate(spec, {"cefr": "B2"}).passed)

    def test_present_rejects_empty(self):
        spec = Assertion("present", "missing")
        self.assertFalse(evaluate(spec, {"missing": []}).passed)
        self.assertFalse(evaluate(spec, {"missing": ""}).passed)
        self.assertTrue(evaluate(spec, {"missing": ["x"]}).passed)

    def test_length_operators(self):
        spec_ge = Assertion("length", "items", op=">=", expected=2)
        self.assertTrue(evaluate(spec_ge, {"items": [1, 2, 3]}).passed)
        self.assertFalse(evaluate(spec_ge, {"items": [1]}).passed)
        spec_le = Assertion("length", "items", op="<=", expected=1)
        self.assertTrue(evaluate(spec_le, {"items": [1]}).passed)
        self.assertFalse(evaluate(spec_le, {"items": [1, 2]}).passed)

    def test_predicate_passes(self):
        spec = Assertion("predicate", predicate=lambda o: o.get("n", 0) > 5)
        self.assertTrue(evaluate(spec, {"n": 7}).passed)
        self.assertFalse(evaluate(spec, {"n": 2}).passed)

    def test_predicate_exception_fails_gracefully(self):
        spec = Assertion("predicate", predicate=lambda _: 1 / 0)
        result = evaluate(spec, {})
        self.assertFalse(result.passed)
        self.assertIn("raised", result.detail)

    def test_dotted_path_walks_nested(self):
        spec = Assertion("equals", path="scores.task", expected=4)
        self.assertTrue(evaluate(spec, {"scores": {"task": 4}}).passed)
        self.assertFalse(evaluate(spec, {"scores": {"task": 3}}).passed)

    def test_missing_path_reports_correctly(self):
        spec = Assertion("present", path="nope.no.path")
        self.assertFalse(evaluate(spec, {}).passed)

    def test_unknown_assertion_kind_fails_safely(self):
        spec = Assertion("invented_kind", path="x")
        self.assertFalse(evaluate(spec, {"x": 1}).passed)


# ── Replay LLM stand-in ────────────────────────────────────────────────
class ReplayLLMTest(unittest.IsolatedAsyncioTestCase):
    async def test_complete_returns_fixed_text_records_calls(self):
        llm = _ReplayLLM("payload-text")
        from app.llm.client import CacheBlock, Message
        from app.llm.models import Tier
        out = await llm.complete(
            tier=Tier.BALANCED,
            system=[CacheBlock("sys", cache=True)],
            messages=[Message(role="user", content="hi")],
            max_tokens=10, temperature=0.2,
        )
        self.assertEqual(out.text, "payload-text")
        self.assertEqual(llm.calls[0]["tier"], Tier.BALANCED)
        self.assertEqual(llm.calls[0]["temperature"], 0.2)


# ── Runner ─────────────────────────────────────────────────────────────
class RunnerTest(unittest.IsolatedAsyncioTestCase):
    async def test_replay_requires_golden_output(self):
        case = EvalCase(id="x", agent="diagnostic",
                        description="missing golden", tags=[],
                        input={"responses": []}, assertions=[],
                        golden_llm_output=None)
        report = await EvalRunner(ADAPTERS).run([case], mode=Mode.REPLAY)
        self.assertEqual(report.n_cases_passed, 0)
        self.assertIn("golden", report.cases[0].error)

    async def test_unknown_agent_reports_clear_error(self):
        case = EvalCase(id="x", agent="not-an-agent",
                        description="no adapter", tags=[],
                        input={}, assertions=[],
                        golden_llm_output="{}")
        report = await EvalRunner(ADAPTERS).run([case], mode=Mode.REPLAY)
        self.assertFalse(report.cases[0].passed)
        self.assertIn("no adapter", report.cases[0].error)

    async def test_assertion_failure_marks_case_failed(self):
        case = EvalCase(
            id="x", agent="diagnostic",
            description="forced fail", tags=[], input={"responses": []},
            # Output says A1 but assertion requires B1 -> must fail.
            assertions=[Assertion("equals", path="cefr_overall", expected="B1")],
            golden_llm_output=json.dumps({
                "cefr_overall": "A1", "skills": {},
                "rationale_ko": "x",
            }),
        )
        report = await EvalRunner(ADAPTERS).run([case], mode=Mode.REPLAY)
        self.assertFalse(report.cases[0].passed)
        self.assertEqual(report.cases[0].n_passed, 0)


# ── Golden registry sanity ─────────────────────────────────────────────
class GoldenRegistryTest(unittest.TestCase):
    def test_registry_has_cases_for_each_high_stakes_agent(self):
        for agent in ("diagnostic", "curriculum", "assessment", "error_correction"):
            self.assertGreaterEqual(
                len(by_agent(agent)), 2,
                f"{agent} needs >=2 golden cases for meaningful regression coverage",
            )

    def test_ids_unique_across_suite(self):
        ids = [c.id for c in ALL_CASES]
        self.assertEqual(len(ids), len(set(ids)), "duplicate case ids")

    def test_smoke_tag_subset_nonempty(self):
        self.assertGreater(len(by_tag("smoke")), 0)

    def test_every_case_targets_a_registered_adapter(self):
        for c in ALL_CASES:
            self.assertIn(c.agent, ADAPTERS,
                          f"case {c.id} targets unknown agent '{c.agent}'")


# ── Full golden suite in replay mode (the headline regression test) ────
class GoldenSuiteSmokeTest(unittest.IsolatedAsyncioTestCase):
    async def test_every_golden_case_passes_in_replay(self):
        report = await EvalRunner(ADAPTERS).run(ALL_CASES, mode=Mode.REPLAY)
        if not report.all_passed:
            failures = [
                f"{c.case_id}: {[a.detail for a in c.assertions if not a.passed]}"
                for c in report.cases if not c.passed
            ]
            self.fail("golden suite regressions:\n  " + "\n  ".join(failures))


if __name__ == "__main__":
    unittest.main()
