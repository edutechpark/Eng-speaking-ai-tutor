// Service Worker registration + subscription handshake.
//
// Why this lives outside React: it's a one-time browser-level concern, not
// rendering. The component (PushPrompt) drives the timing and calls these.

import { fetchVapidPublicKey, subscribe, unsubscribe } from "../api/push";

const SW_PATH = "/sw.js";

export type PushReadiness =
  | "unsupported"        // Service Worker / PushManager not in this browser
  | "disabled"           // server isn't configured (no VAPID keys)
  | "denied"             // user said no — don't re-prompt
  | "granted"            // already subscribed; nothing to do
  | "available";         // can ask the user to opt in

/** What state is push currently in for this browser? */
export async function pushReadiness(): Promise<PushReadiness> {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    return "unsupported";
  }
  const { enabled } = await fetchVapidPublicKey();
  if (!enabled) return "disabled";

  if (Notification.permission === "denied") return "denied";
  // If we already have a subscription, treat as granted.
  const reg = await navigator.serviceWorker.getRegistration(SW_PATH);
  const existing = reg ? await reg.pushManager.getSubscription() : null;
  if (existing) return "granted";
  return "available";
}

/** Ask permission + subscribe + persist. Returns true on full success. */
export async function enablePush(): Promise<boolean> {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) return false;
  const { public_key: vapidPublicKey, enabled } = await fetchVapidPublicKey();
  if (!enabled) return false;

  // Permission first — must be in response to a user gesture (the caller's click).
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return false;

  const reg = await navigator.serviceWorker.register(SW_PATH);
  await navigator.serviceWorker.ready;

  // Some browsers return an existing subscription — that's fine, the server
  // upsert on endpoint dedupes.
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(vapidPublicKey),
  });
  const json = sub.toJSON() as { endpoint: string;
                                 keys: { p256dh: string; auth: string } };
  await subscribe({
    endpoint: json.endpoint, keys: json.keys,
    user_agent: navigator.userAgent,
  });
  return true;
}

/** Revoke locally + tell the server to forget. */
export async function disablePush(): Promise<void> {
  const reg = await navigator.serviceWorker.getRegistration(SW_PATH);
  const sub = reg ? await reg.pushManager.getSubscription() : null;
  if (!sub) return;
  try { await unsubscribe(sub.endpoint); } catch { /* server may be down — local revoke still proceeds */ }
  await sub.unsubscribe();
}

// VAPID public keys arrive as base64url; PushManager wants a Uint8Array.
function urlBase64ToUint8Array(base64Url: string): Uint8Array {
  const padding = "=".repeat((4 - (base64Url.length % 4)) % 4);
  const base64 = (base64Url + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(base64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}
