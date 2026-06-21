import { fetchWithAuth } from "../lib/auth";

// Typed client for /api/motivation/today.
// Backend contract: AGENTS.md §Agent 8 + backend/app/api/motivation.py.

export type AffectiveTone = "ok" | "anxious" | "confident";

export type MotivationCard = {
  state: string;
  tone: AffectiveTone;
  encouragement_ko: string;
  push_copy: string;
  cta_label_ko: string;
};

export async function fetchMotivation(): Promise<MotivationCard> {
  const res = await fetchWithAuth(`/api/motivation/today?learner_id=anon`);
  if (!res.ok) throw new Error(`motivation failed: ${res.status}`);
  return res.json();
}
