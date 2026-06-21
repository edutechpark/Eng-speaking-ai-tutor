# Security policy

## Reporting a vulnerability

Please email **security@example.com** with:

- A description of the issue
- Steps to reproduce (or a minimal PoC)
- The commit hash or release tag you tested against

We'll acknowledge within 3 business days and aim to ship a fix within 14 days
for high-severity issues. Please do not file a public GitHub issue for
exploitable vulnerabilities until a fix is released.

## Threat model summary

This is a Web app + API serving adult ESL learners. The data we hold is:

- Email addresses (auth) — sensitive PII
- Learner CEFR placement and conversation history — moderately sensitive
- Voice audio (transient, not persisted at rest in Phase 1)
- API keys for downstream providers (Anthropic / Deepgram / ElevenLabs /
  Azure / SMTP) — high-value credentials, only on the server

Below are the controls already in code; finding a gap in any of these is
in-scope for the disclosure process above.

## Controls implemented

| Layer | What | Where |
|---|---|---|
| **Auth** | Magic-link (no passwords stored), HS256 JWT with constant-time signature compare, one-time-use tokens with expiry | `app/auth/{jwt,service,store}.py` |
| **Auth gates** | "One generic error" — verify failures return identical message regardless of cause (no user-existence oracle) | `app/auth/service.py:verify_and_issue_jwt` |
| **Transport** | TLS terminated externally; HSTS header added in prod | `app/security/headers.py:build_security_headers` |
| **Headers** | X-Content-Type-Options, X-Frame-Options=DENY, Referrer-Policy=strict-origin-when-cross-origin, Permissions-Policy (microphone=self only), optional CSP | `app/security/headers.py` |
| **CORS** | Explicit allowlist; wildcard banned at startup in prod | `app/security/...` + `app/config.py:validate_for_env` |
| **Body size** | 2 MiB cap (configurable) — 413 before route runs | `app/security/body_limit.py` |
| **Rate limit** | Sliding-window per-IP on `/api/*`, default 120 req/min | `app/security/rate_limit.py` |
| **Errors** | Stack traces never reach the client; consistent JSON envelope with `trace_id` | `app/security/error_handlers.py` |
| **Prod env validation** | App refuses to start on dev defaults (wildcard CORS, localhost DB, missing JWT_SECRET, exposed magic-link token, console email provider, etc.) | `app/config.py:validate_for_env` |
| **LLM output guards** | Server-side gates wrap every LLM output: Curriculum G1–G4, Assessment Bloom gate, Error Correction overcorrection cap, Affective tone vocabulary check | per-agent modules |
| **Push subscriptions** | 410 Gone responses auto-clean dead subscriptions (prevents endless retries against revoked endpoints) | `app/agents/srs.py` + `scripts/push_daily.py` |
| **Provider isolation** | All upstream SDKs (Claude, voice, push) imported lazily; missing credentials degrade to documented stubs instead of crashing | `app/llm/client.py`, `app/voice/*.py`, `app/push/sender.py` |

## Known limitations

- **Audio at rest**: Phase 1 doesn't persist voice clips. If you add audio
  recording, you'll need to revisit at-rest encryption + retention policy.
- **Single-tenant secrets**: Service-wide API keys are shared across all
  learners. Per-learner Bring-Your-Own-Key is out of scope for Phase 1.
- **WebSocket auth**: JWT delivered in the first message (browsers don't
  reliably forward `Authorization` on WS handshakes). Tokens transit over
  TLS but are visible in the message frame.
- **No 2FA / MFA**: Magic link is the only factor.
- **Rate limit is in-memory**: per-instance, not per-cluster. If you run
  multiple replicas, a determined attacker can multiply the budget.
  Move to Redis-backed rate limit when scaling horizontally.
