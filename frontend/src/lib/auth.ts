// Frontend auth state — JWT in localStorage + shared fetch wrapper.
//
// All API clients must go through ``fetchWithAuth`` so:
//   1. The Authorization header is injected when we have a JWT.
//   2. A 401 response auto-clears the stored token (handles server-side JWT
//      rotation / secret change / expiry gracefully — the next request from
//      the user lands them on the login screen instead of a stuck UI).
//
// Storage key is intentionally separate from the learner profile (which can
// outlive a session) so logging out doesn't wipe placement results.

const TOKEN_KEY = "tutor.jwt.v1";

export function loadJwt(): string | null {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
}

export function saveJwt(jwt: string): void {
  localStorage.setItem(TOKEN_KEY, jwt);
}

export function clearJwt(): void {
  localStorage.removeItem(TOKEN_KEY);
}

/** ``fetch`` + Authorization header (when JWT present) + 401 auto-logout. */
export async function fetchWithAuth(input: RequestInfo, init?: RequestInit): Promise<Response> {
  const jwt = loadJwt();
  const headers = new Headers(init?.headers);
  if (jwt) headers.set("Authorization", `Bearer ${jwt}`);
  const res = await fetch(input, { ...init, headers });
  if (res.status === 401 && jwt) {
    // Server says our token's no good — clear it so the next render shows
    // the login screen. We don't redirect here; the App's useEffect on
    // ``loadJwt`` picks up the change on next mount.
    clearJwt();
  }
  return res;
}
