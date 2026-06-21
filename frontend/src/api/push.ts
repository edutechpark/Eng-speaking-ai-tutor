import { fetchWithAuth } from "../lib/auth";

// Typed client for /api/push/*.
// Backend contract: backend/app/api/push.py.

export type VapidPublicKeyResponse = {
  public_key: string;
  enabled: boolean;
};

export type SubscribePayload = {
  endpoint: string;
  keys: { p256dh: string; auth: string };
  user_agent?: string;
};

const LEARNER = "anon";        // Phase 1 — single anonymous learner

export async function fetchVapidPublicKey(): Promise<VapidPublicKeyResponse> {
  const res = await fetchWithAuth("/api/push/vapid-public-key");
  if (!res.ok) throw new Error(`vapid key failed: ${res.status}`);
  return res.json();
}

export async function subscribe(payload: SubscribePayload): Promise<void> {
  const res = await fetchWithAuth("/api/push/subscribe", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ learner_id: LEARNER, ...payload }),
  });
  if (!res.ok) throw new Error(`subscribe failed: ${res.status}`);
}

export async function unsubscribe(endpoint: string): Promise<void> {
  const res = await fetchWithAuth("/api/push/unsubscribe", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ learner_id: LEARNER, endpoint }),
  });
  if (!res.ok) throw new Error(`unsubscribe failed: ${res.status}`);
}
