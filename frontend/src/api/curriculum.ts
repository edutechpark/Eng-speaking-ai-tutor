import { fetchWithAuth } from "../lib/auth";

// Typed client for /api/curriculum/*.
// Backend contract: AGENTS.md §Agent 5 + backend/app/api/curriculum.py.

export type NextActivity = {
  domain: number;
  scenario_id: string;
  target_cefr: string;
  rationale_ko: string;
  include_srs_review: boolean;
  estimated_minutes: number;
};

export async function fetchNextActivity(params: {
  learnerCefr: string;
  goal?: string;
  completedScenarioIds?: string[];
  dueSrsCount?: number;
}): Promise<NextActivity> {
  const res = await fetchWithAuth("/api/curriculum/next", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      learner_cefr: params.learnerCefr,
      goal: params.goal ?? "일상 생활영어 회화 자신감",
      completed_scenario_ids: params.completedScenarioIds ?? [],
      due_srs_count: params.dueSrsCount ?? 0,
    }),
  });
  if (!res.ok) throw new Error(`recommendation failed: ${res.status}`);
  return res.json();
}
