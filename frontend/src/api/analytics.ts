import { fetchWithAuth } from "../lib/auth";

// Typed client for /api/analytics/dashboard.
// Backend contract: AGENTS.md §Agent 7 + backend/app/api/analytics.py.

export type DomainProgress = {
  number: number;
  name: string;
  total: number;
  attempted: number;
  mastered: number;
  pct: number;
};

export type Dashboard = {
  cefr_overall: string;
  streak_days: number;
  sessions_last_7d: number;
  minutes_last_7d: number;
  avg_score_last_7d: number;
  srs_due_today: number;
  weak_areas: string[];
  mastery_by_domain: DomainProgress[];
  insight_ko: string;
};

export async function fetchDashboard(cefr: string): Promise<Dashboard> {
  const res = await fetchWithAuth(
    `/api/analytics/dashboard?learner_id=anon&cefr=${encodeURIComponent(cefr)}`,
  );
  if (!res.ok) throw new Error(`dashboard failed: ${res.status}`);
  return res.json();
}
