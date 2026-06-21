// Typed client for /api/auth/*.
// Backend contract: backend/app/api/auth.py.

import { fetchWithAuth } from "../lib/auth";

export type LearnerOut = { id: string; email: string };

export type RequestMagicLinkResponse = {
  sent: boolean;
  /** Populated only when ``EXPOSE_MAGIC_LINK_TOKEN=true`` (dev mode). */
  dev_token?: string | null;
};

export type VerifyResponse = {
  jwt: string;
  learner: LearnerOut;
};

export async function requestMagicLink(email: string): Promise<RequestMagicLinkResponse> {
  const res = await fetchWithAuth("/api/auth/request-magic-link", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  if (!res.ok) throw new Error(`request-magic-link failed: ${res.status}`);
  return res.json();
}

export async function verifyMagicLink(token: string): Promise<VerifyResponse> {
  const res = await fetchWithAuth("/api/auth/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
  });
  if (!res.ok) throw new Error(`verify failed: ${res.status}`);
  return res.json();
}

/** Returns {learner} when JWT valid, {learner: null} when unauthenticated. */
export async function fetchMe(): Promise<{ learner: LearnerOut | null }> {
  const res = await fetchWithAuth("/api/auth/me");
  if (!res.ok) return { learner: null };
  return res.json();
}
