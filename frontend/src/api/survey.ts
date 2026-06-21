// Typed client for /api/survey/*.
// Backend contract: backend/app/api/survey.py.

import { fetchWithAuth } from "../lib/auth";

export async function submitAffectiveSurvey(params: {
  confidence: number;        // 1..5
  note?: string;
}): Promise<void> {
  const res = await fetchWithAuth("/api/survey/affective", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      confidence: params.confidence,
      note: params.note,
    }),
  });
  if (!res.ok) throw new Error(`survey failed: ${res.status}`);
}
