# Project status — single page

> Where everything is, what's done, where to look next.
> Last updated: 2026-06.

## What this is

A voice-first English-conversation tutor for Korean adult learners. The
market analysis in [`ref/tutor_research.md`](ref/tutor_research.md) named
**speaking-anxiety reduction** and **personalized daily management** as
the highest-leverage product values; everything below operationalizes
those into code.

```
시장 분석 (research) → 개발계획서 (DEVELOPMENT_PLAN) → 11개 에이전트 + 5개 도메인
  → 닫힌 페다고지 루프(SRS · Mastery) → 음성 회화 코어
  → 인증·영속성·푸시·보안 → CI·이미지·배포 → 베타 측정 인프라
```

## At a glance

| Pillar | Status | Where to look |
|---|---|---|
| **11 core agents** | All 11 shipped | [`docs/AGENTS.md`](docs/AGENTS.md) · `backend/app/agents/` |
| **5 domains × 15 scenarios** | 15 hand-curated + Agent 9 무한 확장 | `backend/app/content/` · [`docs/SKILLS.md`](docs/SKILLS.md) |
| **2 closed pedagogy loops** | SRS (expression-level) + Mastery (scenario-level) | `backend/app/{srs,assessment}/` |
| **Voice loop** | STT(Deepgram) + Pronunciation(Azure) + TTS(ElevenLabs), stub fallback | `backend/app/voice/` |
| **Frontend** | 8 screens (Placement·Picker·Conv·Review·Dashboard·Login·Push·Survey) | `frontend/src/components/` |
| **Auth + multi-tenant** | Magic-link + JWT, email delivery (Console/SMTP) | `backend/app/auth/`, `backend/app/email/` |
| **Persistence** | 5 stores × {memory, sqlite, postgres} + Alembic | `backend/app/storage/`, `backend/alembic/` |
| **Push** | Web Push (VAPID), daily cron sidecar | `backend/app/push/`, `frontend/public/sw.js` |
| **Security** | Headers · CORS · rate-limit · body cap · prod env gate | `backend/app/security/` |
| **Tests** | 280 unit (245 active + 35 backend-gated) + 12 LLM eval goldens | `backend/tests/`, `backend/app/eval/` |
| **CI** | 4 gates (lint·unit·eval·py_compile) + live-eval workflow | [`.github/workflows/`](.github/workflows/) |
| **Containerized** | backend + frontend Dockerfile + prod compose | [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) |
| **Beta measurement** | AffectiveSurvey + cohort metrics CLI | `backend/scripts/metrics.py` |
| **Health probes** | `/healthz` (liveness) + `/readyz` (deep) | `backend/app/api/health.py` |

## How a request flows (the canonical path)

```
        ┌─ POST /api/conversation/turn  (REST text) ──┐
Browser ┤                                              ├── current_learner_id (Depends)
        └─ WS  /ws/voice               (binary audio) ─┘     ├ JWT present → real learner_id
                                                              └ absent     → "anon"

         → Orchestrator (Agent 0)
            ├ Conversation Partner (Agent 1, Haiku, streaming)
            │   • i+1 difficulty (CEFR ladder)
            │   • Implicit recast (no explicit grammar lecture)
            │   • Swain pushed-output nudge on short replies
            │   • ZPD 3-tier scaffolding via suggest_followup
            │
            └ async FeedbackRunner
               ├ Error Correction  (Agent 3, Sonnet)  — anxiety gate
               └ Pronunciation Coach (Agent 4, KO-L1 KB + Haiku)

         → used_expressions → SrsStore  ─┐
         → session_finish → Assessment   ─┤  closed pedagogy loops
            (Agent 10, Opus, Bloom gate) ─┘

         → Curriculum (Agent 5, Sonnet, G1–G4 server-side guards)
            reads: mastery, due_srs_count, recent_perf
            outputs: NextActivity for the ScenarioPicker

         → Analytics (Agent 7) reads everything →
            Motivation (Agent 8) reads Analytics → sets affective_tone
            (six states, vocab matches LearnerProfile.affective_tone exactly)
```

## Server-side LLM gates (why this is safe at scale)

LLMs propose; servers enforce. Every LLM output passes a deterministic gate
before it can affect the learner — model drift or prompt injection can't
break the pedagogy contract.

| Agent | Gate | Catches |
|---|---|---|
| Curriculum G1 | scenario_id must exist | hallucinated ids |
| Curriculum G2 | target_cefr within ±1 of learner CEFR | A1→B2 jumps |
| Curriculum G3 | due_srs_count≥5 forces SRS review | LLM omitting review |
| Curriculum G4 | cold-start picks easiest at-level | new learners stranded |
| Assessment | Bloom: task≥4 AND every axis≥3 → mastered | inflated grades |
| Error Correction | overcorrection cap (≤2 errors per turn) | affective filter spike |
| Error Correction | anxiety gate (show_now=false when anxious) | interrupting mid-flow |
| Affective tone | vocabulary must match LearnerProfile enum | drift across modules |
| Content Generator | id prefix · key_expressions≥4 · CEFR valid | broken scenarios |
| Content Generator | static-first id collision policy | curated work overridden |
| Content Generator | approved flag on disk | un-reviewed content auto-load |

## Where each thing lives

```
backend/app/
  agents/          11 agents (numbered 0–10)
  llm/             Claude client, 3-tier routing, prompt caching, JSON utils
  voice/           STT/TTS/pronunciation adapters + Korean L1 phoneme KB
  content/         5 domains × scenarios + Agent 9 generated/ overlay
  contentgen/      Agent 9 schema + validation
  diagnostic/      Agent 2 probes + placement session store
  curriculum/      LearningState + MasteryStore
  srs/             FSRS-style scheduler + store
  feedback/        ErrorReport + PronunciationFeedback + async runner
  analytics/       Event log + aggregator + cohort projections
  affective/       Motivation 6-state + tone vocabulary
  assessment/      4-axis rubric + Bloom mastery threshold
  auth/            JWT (HS256 stdlib) + magic-link service
  email/           Console + SMTP senders + template
  push/            VAPID sender + subscription store
  eval/            Framework + adapters + 12 golden cases
  security/        Headers · body cap · rate limit · error envelope
  storage/         SQLAlchemy engine + 5 stores' models/impls + Alembic
  api/             FastAPI routers (one per resource)
  schemas/         Pydantic request/response shapes
backend/scripts/   CLI tools (contentgen · eval · push_daily · metrics · run_daily_loop)
backend/alembic/   Migration scripts
backend/tests/     280 unit tests (stdlib-only run path)
frontend/src/      Vite React PWA
infra/             docker-compose (dev) + docker-compose.prod.yml + DB schema
docs/              DEVELOPMENT_PLAN · AGENTS · SKILLS · DEPLOYMENT
```

## Read this next

For a deep dive on any pillar:

- **Pedagogy + agent design** → [`docs/AGENTS.md`](docs/AGENTS.md)
- **What skills the project needs (and where)** → [`docs/SKILLS.md`](docs/SKILLS.md)
- **Why this project exists (market + design rationale)** → [`docs/DEVELOPMENT_PLAN.md`](docs/DEVELOPMENT_PLAN.md)
- **Deploy it for real** → [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)
- **Contribute** → [`CONTRIBUTING.md`](CONTRIBUTING.md)
- **Security model + disclosure** → [`SECURITY.md`](SECURITY.md)

## Genuinely remaining work (non-code, mostly)

The codebase is feature-complete for a first-cohort beta. What's left is
operational and product-shaped:

1. Stand up production (Postgres + SMTP + provider keys — see DEPLOYMENT)
2. Recruit 20–50 beta learners; run `make metrics` weekly
3. Hire a content reviewer for Agent 9 batches
4. Visual design polish (current UI is functional, not branded)
5. Korean-language marketing site

The DEVELOPMENT_PLAN §15 "verification" checklist is satisfied. The system
is ready to learn from real users.
