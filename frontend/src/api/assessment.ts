import { fetchWithAuth } from "../lib/auth";

// Typed client for /api/session/*.
// Backend contract: AGENTS.md §Agent 10 + backend/app/api/assessment.py.

import { ChatTurn } from "./client";

export type MasteryVerdict = {
  scenario_id: string;
  cefr_target: string;
  scores: { task: number; accuracy: number; fluency: number; pronunciation: number };
  mastered: boolean;
  missing: string[];
  rationale_ko: string;
  next_check_after_days: number;
};

/** Convert client-side chat history into the backend's turn record shape. */
export async function finishSession(params: {
  scenarioId: string;
  turns: ChatTurn[];
  usedExpressions: string[];
}): Promise<MasteryVerdict> {
  const learnerTurns = params.turns
    .filter((t) => t.role === "user")
    .map((t) => ({ learner_text: t.content }));
  const res = await fetchWithAuth("/api/session/finish", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      learner_id: "anon",
      scenario_id: params.scenarioId,
      turns: learnerTurns,
      used_expressions: params.usedExpressions,
    }),
  });
  if (!res.ok) throw new Error(`finish failed: ${res.status}`);
  return res.json();
}
