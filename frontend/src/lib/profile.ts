// Learner profile persisted to localStorage so the placement result feeds the
// Conversation Partner's i+1 adaptation across sessions (no auth in Phase 1).
// Replace with a server-backed profile when auth + Postgres land.

import { CEFREstimate } from "../api/diagnostic";
import { AffectiveTone } from "../api/motivation";

const KEY = "tutor.profile.v1";
const TONE_KEY = "tutor.affective_tone.v1";

export type LearnerProfile = {
  cefr_overall: string;                            // "A1" | "A2" | "B1" | ...
  skills: Record<string, string>;
  strengths: string[];
  weaknesses: string[];
  rationale_ko: string;
  placed_at: string;                               // ISO timestamp
};

// Affective tone is short-lived (per-day) so it lives in its own key and is
// refreshed by /api/motivation/today on the Picker screen.
export function loadAffectiveTone(): AffectiveTone {
  const t = localStorage.getItem(TONE_KEY);
  return (t === "anxious" || t === "confident" ? t : "ok") as AffectiveTone;
}

export function saveAffectiveTone(tone: AffectiveTone): void {
  localStorage.setItem(TONE_KEY, tone);
}

export function loadProfile(): LearnerProfile | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as LearnerProfile) : null;
  } catch {
    return null;
  }
}

export function saveProfile(estimate: CEFREstimate): LearnerProfile {
  const profile: LearnerProfile = {
    cefr_overall: estimate.cefr_overall,
    skills: estimate.skills || {},
    strengths: estimate.strengths || [],
    weaknesses: estimate.weaknesses || [],
    rationale_ko: estimate.rationale_ko || "",
    placed_at: new Date().toISOString(),
  };
  localStorage.setItem(KEY, JSON.stringify(profile));
  return profile;
}

export function clearProfile(): void {
  localStorage.removeItem(KEY);
  localStorage.removeItem(TONE_KEY);
}
