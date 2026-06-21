import { fetchWithAuth } from "../lib/auth";

// Typed client for /api/diagnostic/*.
// Backend contract: AGENTS.md §Agent 2 + backend/app/api/diagnostic.py.

export type Probe = {
  id: string;
  cefr_target: string;
  skill: string;
  prompt_en: string;
  instruction_ko: string;
};

export type CEFREstimate = {
  cefr_overall: string;
  skills: Record<string, string>;     // vocab/grammar/fluency/pronunciation
  strengths: string[];
  weaknesses: string[];
  rationale_ko: string;
};

export type StartResponse = {
  session_id: string;
  probe: Probe;
  total_probes: number;
};

export type RespondResponse = {
  next_probe: Probe | null;
  estimate: CEFREstimate | null;       // present only on the final response
  remaining: number;
};

export async function startPlacement(): Promise<StartResponse> {
  const res = await fetchWithAuth("/api/diagnostic/start", { method: "POST" });
  if (!res.ok) throw new Error(`start failed: ${res.status}`);
  return res.json();
}

export async function respondToProbe(params: {
  sessionId: string;
  probeId: string;
  text: string;
}): Promise<RespondResponse> {
  const res = await fetchWithAuth("/api/diagnostic/respond", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: params.sessionId,
      probe_id: params.probeId,
      text: params.text,
    }),
  });
  if (!res.ok) throw new Error(`respond failed: ${res.status}`);
  return res.json();
}
