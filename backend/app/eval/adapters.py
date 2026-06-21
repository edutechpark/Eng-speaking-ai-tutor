"""Agent adapters for the eval runner.

Each adapter:
  1. Constructs the agent with the provided LLM.
  2. Converts the case's free-form ``input`` dict into the agent's typed input.
  3. Calls the agent and returns a plain dict (so assertions can walk it).

Adapter names match ``EvalCase.agent``; the registry below is consumed by
``EvalRunner``.
"""
from __future__ import annotations

from app.agents.assessment import Assessment
from app.agents.curriculum import CurriculumPath
from app.agents.diagnostic import Diagnostic
from app.agents.error_correction import ErrorCorrection
from app.agents.base import LearnerProfile, TurnContext
from app.assessment.schema import SessionPerformance, TurnRecord
from app.content.registry import ALL_SCENARIOS
from app.content.schema import Scenario
from app.curriculum.schema import (
    LearningState, MasteryRecord, RecentPerformance,
)
from app.diagnostic.schema import ProbeResponse
from app.eval.schema import EvalCase


async def _diagnostic(case: EvalCase, llm) -> dict:
    responses = [
        ProbeResponse(probe_id=r["probe_id"], text=r["text"])
        for r in case.input.get("responses", [])
    ]
    est = await Diagnostic(llm).estimate(responses)
    return est.to_dict()


async def _curriculum(case: EvalCase, llm) -> dict:
    inp = case.input
    state = LearningState(
        learner_cefr=inp.get("learner_cefr", "A1"),
        goal=inp.get("goal", "회화 자신감"),
        mastery=[
            MasteryRecord(
                scenario_id=m["scenario_id"], cefr=m.get("cefr", "A1"),
                score_avg=float(m.get("score_avg", 0)),
                mastered=bool(m.get("mastered", False)),
            )
            for m in inp.get("mastery", [])
        ],
        recent=RecentPerformance(),
        due_srs_count=int(inp.get("due_srs_count", 0)),
        completed_scenario_ids=list(inp.get("completed_scenario_ids", [])),
    )
    available = list(ALL_SCENARIOS.values())
    rec = await CurriculumPath(llm).recommend_next(state, available)
    return rec.to_dict()


async def _assessment(case: EvalCase, llm) -> dict:
    inp = case.input
    scenario_id = inp.get("scenario_id", "d1_first_meeting")
    scenario: Scenario = ALL_SCENARIOS[scenario_id]
    perf = SessionPerformance(
        scenario_id=scenario.id, cefr_target=scenario.cefr_target,
        can_do=scenario.can_do,
        turns=[TurnRecord(learner_text=t) for t in inp.get("learner_turns", [])],
        used_expressions=inp.get("used_expressions", []),
        prior_mastery_attempts=int(inp.get("prior_mastery_attempts", 0)),
    )
    verdict = await Assessment(llm).judge(perf)
    return verdict.to_dict()


async def _error_correction(case: EvalCase, llm) -> dict:
    inp = case.input
    scenario_id = inp.get("scenario_id", "d1_first_meeting")
    ctx = TurnContext(
        learner=LearnerProfile(
            id="anon",
            cefr_overall=inp.get("cefr_overall", "A1"),
            affective_tone=inp.get("affective_tone", "ok"),
        ),
        scenario=ALL_SCENARIOS[scenario_id],
        user_text=inp.get("learner_text", ""),
    )
    report = await ErrorCorrection(llm).analyze(ctx)
    return {
        "show_now": report.show_now,
        "praise": report.praise,
        "errors": [
            {"span": e.span, "error_type": e.error_type,
             "correction": e.correction, "explanation_ko": e.explanation_ko,
             "feedback_mode": e.feedback_mode, "severity": e.severity}
            for e in report.errors
        ],
    }


ADAPTERS = {
    "diagnostic": _diagnostic,
    "curriculum": _curriculum,
    "assessment": _assessment,
    "error_correction": _error_correction,
}
