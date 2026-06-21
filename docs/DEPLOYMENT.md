# Deployment runbook

> Phase 1 codebase, ready for first-cohort beta. This document is the
> concrete checklist to take it from a green `make check` to a live URL.

## TL;DR pre-flight checklist

```
[ ] Domain + TLS certificate
[ ] Postgres 15+ instance (managed: Supabase / Neon / RDS / etc.)
[ ] Redis (optional — only used as future-proofing; not required for Phase 1)
[ ] ANTHROPIC_API_KEY
[ ] STT/TTS/Pronunciation provider keys (Deepgram + ElevenLabs + Azure)
[ ] VAPID keypair (for daily push)
[ ] SMTP credentials (for magic-link delivery)
[ ] JWT secret (256-bit)
[ ] App docker image built + pushed
```

## 1) Provision secrets

```bash
# JWT secret — 256-bit URL-safe
python -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(64))"

# VAPID keypair for Web Push
pip install py-vapid
python -c "from py_vapid import Vapid01; v=Vapid01(); v.generate_keys(); \
           print('VAPID_PUBLIC_KEY=', v.public_key_to_string()); \
           print('VAPID_PRIVATE_KEY=', v.private_key_to_string())"
```

Provider keys (account creation outside scope):
- **Anthropic** — claude.ai/console → API Keys
- **Deepgram** — console.deepgram.com → API Keys (need `transcribe` permission)
- **ElevenLabs** — elevenlabs.io/app → Settings → API key
- **Azure Speech** — portal.azure.com → Cognitive Services → Speech (need region)
- **Postmark/Mailgun/SES** — for SMTP magic-link delivery

## 2) Production .env

Strict validation (`app/config.py:validate_for_env`) refuses to start when prod
is missing any of these, so the failure is loud and immediate:

```ini
APP_ENV=prod

ANTHROPIC_API_KEY=sk-ant-...
MODEL_REALTIME=claude-haiku-4-5
MODEL_BALANCED=claude-sonnet-4-6
MODEL_DEEP=claude-opus-4-7

# Voice providers
STT_PROVIDER=deepgram               DEEPGRAM_API_KEY=...
TTS_PROVIDER=elevenlabs             ELEVENLABS_API_KEY=...
PRONUNCIATION_PROVIDER=azure        AZURE_SPEECH_KEY=...  AZURE_SPEECH_REGION=koreacentral

# Persistence
STORAGE_BACKEND=postgres
DATABASE_URL=postgresql+psycopg2://tutor:STRONG_PASS@db.example.com:5432/tutor

# Security
CORS_ORIGINS=https://app.example.com   # explicit; '*' forbidden in prod
MAX_REQUEST_BYTES=2097152
RATE_LIMIT_PER_IP=120
RATE_LIMIT_WINDOW_SECONDS=60
CONTENT_SECURITY_POLICY=default-src 'self'; connect-src 'self' https://api.example.com; img-src 'self' data:; script-src 'self'; style-src 'self' 'unsafe-inline'

# Auth + email
JWT_SECRET=...                       EXPOSE_MAGIC_LINK_TOKEN=false
EMAIL_PROVIDER=smtp
EMAIL_FROM=오늘의 영어 <noreply@example.com>
APP_BASE_URL=https://app.example.com
SMTP_HOST=smtp.postmarkapp.com       SMTP_PORT=587
SMTP_USER=...                        SMTP_PASSWORD=...

# Push
VAPID_PUBLIC_KEY=...                 VAPID_PRIVATE_KEY=...
VAPID_SUBJECT=mailto:admin@example.com
```

## 3) First migration

The app skips `create_all` in prod — Alembic owns the schema:

```bash
# From inside the image (or via init container)
cd backend && alembic upgrade head        # applies 0001_init
alembic current                           # confirm: "0001 (head)"
```

## 4) Bring up the stack

The full prod stack lives in `infra/docker-compose.prod.yml` — backend +
Postgres + push-daily scheduler sidecar + frontend (nginx serving the SPA
and reverse-proxying `/api` + `/ws` to the backend). Front it with TLS
externally (Caddy / Cloudflare tunnel / nginx-proxy / your platform).

```bash
make docker-build         # build backend + frontend images
make docker-up            # backend on 127.0.0.1:8000, frontend on :8080
make docker-logs          # tail everything

# First-time DB schema (the backend in prod does NOT auto-create — Alembic
# owns the schema):
docker compose -f infra/docker-compose.prod.yml exec backend alembic upgrade head
```

Manual / non-docker run is still supported — drop into a venv and:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4

# Liveness / config sanity (no auth required):
curl -s https://api.example.com/healthz | jq
# Expect:
# {
#   "status": "ok", "app_env": "prod",
#   "anthropic_key_set": true,
#   "stt_active": "DeepgramSTT", "tts_active": "ElevenLabsTTS",
#   "pronunciation_active": "AzurePronunciation", ...
# }

# Eval golden suite (replay mode — no API calls):
make eval
# Optional: live eval (real Claude — costs tokens)
make eval-live
```

If any `*_active` field comes back as `StubXxx` while the corresponding
`*_provider` is set to a paid provider, **stop and check credentials** —
the factory silently fell back to a stub (which is the right ergonomics
for dev but a misconfig in prod).

## 5) Schedule the daily push

**Docker compose deployment**: nothing to do — the `push-daily` sidecar in
`infra/docker-compose.prod.yml` runs `scripts.run_daily_loop` at 23:00 UTC
(≈ 08:00 KST) inside its own container. Adjust the `--hour` flag in the
compose file if your audience lives elsewhere.

**Bare-metal deployment**: install a cron entry instead:
```cron
# /etc/cron.d/tutor-daily-push
0 23 * * *  cd /srv/tutor/backend && /usr/bin/python -m scripts.push_daily \
  >> /var/log/tutor/push.log 2>&1
```

The job is idempotent and self-cleans dead subscriptions (HTTP 410 returns
remove the row), so re-running is safe.

## 6) Observability + alerts (recommended)

The app emits structured JSON logs with `trace_id`. Ship to your log store
(Datadog / CloudWatch / Loki / etc.) and alert on:

| Signal | Threshold | Why |
|---|---|---|
| `llm.complete` p99 latency | > 3s for 5 min | Claude provider degradation |
| `unhandled_exception` rate | any spike | bug surfaced in `app.security.errors` |
| `auth.magic_link_issued.email_delivered=false` | > 1% over 1h | SMTP misconfig |
| `srs.enqueue` rate drop | > 80% week-over-week | conversation loop regression |
| `push.send_failed` `outcome=gone` | > 30%/day for 3 days | learners offboarding |

`/healthz` is your liveness probe. `/api/auth/me` (no auth needed) is a
cheap readiness probe.

## 7) Beta cohort measurement

The beta-validation toolkit is built in:

```bash
# Cohort-wide KPI snapshot — DEVELOPMENT_PLAN §10
python -m scripts.metrics                # pretty-printed
python -m scripts.metrics --json         # for piping into a dashboard / cron
```

KPIs emitted:
- 1-day / 7-day / 30-day active learners
- D1 / D7 / D30 retention (cohort-based)
- Estimated minutes per active day (7d)
- Domain mastery rate (per of 5 domains)
- Self-reported confidence trend (7d/30d means, sample size)

Set up a weekly digest:
```cron
# Monday 09:00 UTC, post snapshot to a Slack webhook
0 9 * * 1  cd /srv/tutor/backend && \
  python -m scripts.metrics --json | curl -X POST -d @- \
  -H 'Content-Type: application/json' "$SLACK_WEBHOOK"
```

## 8) Rollback

```bash
# Code rollback: re-deploy prior image. Stateless service, no extra steps.

# Schema rollback (one revision):
cd backend && alembic downgrade -1

# Full feature kill-switches via env (no redeploy needed if you can change env):
JWT_SECRET=                  # disables auth, every request -> "anon"
VAPID_PUBLIC_KEY=            # daily push CLI becomes a no-op
STT_PROVIDER=stub            # voice loop falls back to canned transcripts
TTS_PROVIDER=stub            # frontend SpeechSynthesis fallback
```

## 9) Backup + restore

The single piece of state worth backing up is Postgres:

```bash
# Daily logical backup (managed Postgres usually does this automatically)
pg_dump "$DATABASE_URL" | gzip > tutor-$(date +%F).sql.gz

# Test restore quarterly
gunzip -c tutor-2026-06-20.sql.gz | psql "$RESTORE_TEST_URL"
```

In-process state (the placement/SRS/etc. in-memory stores) is only relevant
when `STORAGE_BACKEND=memory`; in prod, Postgres holds it all.

## 10) Day-2 ops references

- Model upgrade gate: [CONTRIBUTING.md §Model upgrades](../CONTRIBUTING.md#model-upgrades)
- Migrating a new store to SQLAlchemy: [CONTRIBUTING.md §Migrating a store](../CONTRIBUTING.md#migrating-a-store-to-sqlalchemy)
- Content generation (Agent 9 CLI): `make contentgen-list` + scripts/contentgen.py
- Eval suite (replay/live): `make eval` / `make eval-live`
