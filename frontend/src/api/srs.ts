import { fetchWithAuth } from "../lib/auth";

// Typed client for /api/srs/*.
// Backend contract: AGENTS.md §Agent 6 + backend/app/api/srs.py.

export type SrsRating = "again" | "hard" | "good" | "easy";

export type DueItem = {
  expression: string;
  scenario_id_origin: string;
  stability_days: number;
  reps: number;
  context_variation_en: string;
};

export type DueResponse = {
  items: DueItem[];
  count_due_total: number;
};

const LEARNER = "anon";        // Phase 1 — single anonymous learner

export async function fetchDueCount(): Promise<number> {
  const res = await fetchWithAuth(`/api/srs/count?learner_id=${LEARNER}`);
  if (!res.ok) return 0;          // soft-fail: badges shouldn't break the app
  const data = await res.json();
  return data.count_due ?? 0;
}

export async function fetchDue(limit = 10): Promise<DueResponse> {
  const res = await fetchWithAuth(`/api/srs/due?learner_id=${LEARNER}&limit=${limit}`);
  if (!res.ok) throw new Error(`due failed: ${res.status}`);
  return res.json();
}

export async function recordReview(params: {
  expression: string;
  rating: SrsRating;
}): Promise<{ next_review_in_days: number; reps: number }> {
  const res = await fetchWithAuth("/api/srs/review", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      learner_id: LEARNER,
      expression: params.expression,
      rating: params.rating,
    }),
  });
  if (!res.ok) throw new Error(`review failed: ${res.status}`);
  return res.json();
}
