# Contributing

> If a single command does what you want, `make <target>` is the one.
> See `make help` for the menu. The CI pipeline (`.github/workflows/ci.yml`)
> runs the same commands — "passes locally" → "passes CI".

## The four CI gates

| Gate | Command | What it catches |
|---|---|---|
| **Lint** | `make lint` | Style + unused imports + module-level import order (`ruff`). |
| **Unit tests** | `make test` | 134 tests of our parsing/gating/fallback logic with a `FakeLLM`. ~0.1s, no network, no API keys. |
| **Eval golden** | `make eval` | 12 cases for the 4 high-stakes agents (Diagnostic/Curriculum/Assessment/Error Correction). Replay mode — no network, no API keys. Asserts semantic properties of LLM-fed outputs (e.g. CEFR jumps blocked, anxiety gate fires). |
| **Compile** | (part of `make check`) | `py_compile` over every `.py` — catches syntax errors in modules that need third-party deps to actually import. |

`make check` runs all four sequentially. CI runs them in parallel jobs.

## Two testing layers — what goes where

**`tests/test_*.py` (unit tests)** verify **our code**: parsing, gating,
fallbacks, routing. They use a `FakeLLM` that returns predetermined text,
so they're fast and deterministic. New agent code → new unit tests.

**`app/eval/golden/*_cases.py` (eval cases)** verify **semantic properties
of the agent's output**. Each case has a captured LLM response and a list
of assertions on the parsed result. In `replay` mode they catch regressions
in our parsing/gating against a frozen LLM output; in `live` mode (`make
eval-live`, needs `ANTHROPIC_API_KEY`) they catch model drift on upgrades.
New agent prompt change OR new contract guarantee → new eval case.

## Adding a new agent

1. `backend/app/agents/<name>.py` — the agent class.
2. `backend/tests/test_<name>.py` — unit tests with `FakeLLM`.
3. Wire into `backend/app/deps.py` and (if HTTP-facing) `backend/app/api/<name>.py`
   + `backend/app/main.py`.
4. Add an entry to `backend/app/eval/adapters.py` so eval cases can target it.
5. Author 2-4 golden cases in `backend/app/eval/golden/<name>_cases.py`.
   Tag at least one `smoke` and one `regression`.
6. Document role + prompt design in `docs/AGENTS.md`.

## Database migrations (Alembic)

All 5 stores' tables are managed by Alembic in production. The bootstrap
(`Base.metadata.create_all`) still runs for SQLite (dev/tests) — Postgres
is owned exclusively by migration scripts.

```bash
make db-migrate                       # apply pending (upgrade head)
make db-current                       # what revision is the DB on?
make db-history                       # full migration chain
make db-rollback                      # downgrade one step
make db-revision M="add streak"       # autogenerate from model diffs
```

After editing `app/storage/models.py`:

1. Run `make db-revision M="<short description>"` against a dev DB on the
   prior revision. Alembic diffs the metadata against the live schema and
   writes a new file in `alembic/versions/`.
2. Review the generated `upgrade()` / `downgrade()` — autogenerate doesn't
   catch index renames, server defaults, or check constraints. Fix by hand.
3. Run `make db-migrate` to apply it locally, then run the test suite. The
   `MigrationSanityTest` ensures `Base.metadata` and the migration chain
   agree.
4. Commit both the model edit AND the migration file in the same PR.

## Migrating a store to SQLAlchemy

`MasteryStore` is the worked example. To migrate the remaining 5 in-memory
stores (Placement / SRS / Analytics / Push / Diagnostic session), repeat
the template:

1. **Add the row model** in `backend/app/storage/models.py` mirroring the
   existing dataclass shape. Use portable types (`Uuid`, `JSON`, `String`,
   `Float`, `Boolean`, `DateTime`); avoid Postgres-only types.
2. **Implement `SQLAlchemy<X>Store`** in
   `backend/app/storage/sqlalchemy_<x>_store.py`. Open a short-lived session
   per method (`with self._session_factory() as session, session.begin():`).
   The Protocol surface stays exactly the same as the in-memory store.
3. **Add a factory** in `backend/app/storage/factory.py`:
   ```python
   def make_<x>_store(backend, database_url):
       if backend == "memory":
           return InMemory<X>Store()
       init_storage(backend, database_url)
       _, sf = get_engine(backend, database_url)
       return SQLAlchemy<X>Store(sf)
   ```
4. **Switch `deps.py`** from `InMemory<X>Store()` to the factory:
   ```python
   @lru_cache
   def get_<x>_store():
       from app.storage.factory import make_<x>_store
       s = get_settings()
       return make_<x>_store(s.storage_backend, s.database_url)
   ```
5. **Contract tests** in `tests/test_storage.py`: define a `_<X>StoreContract`
   mixin with the shared assertions, then two `TestCase` subclasses (one
   for InMemory, one for SQLAlchemy). The SQLAlchemy subclass should skip
   cleanly when SQLAlchemy isn't installed.

Result: the same `STORAGE_BACKEND` env var routes that store too; no code
outside the storage layer changes.

## Model upgrades

When Anthropic ships a new model:

1. Bump `MODEL_REALTIME` / `MODEL_BALANCED` / `MODEL_DEEP` in `.env.example`.
2. Trigger the **Eval (live)** GitHub Actions workflow manually
   (`workflow_dispatch`).
3. Inspect the report. For each failure: fix the prompt/gate, or pin the
   prior model for that tier.
4. For improvements: re-capture goldens by calling the agent in `live` mode
   and pasting the new LLM text into the case's `golden_llm_output`.

## Project layout cheat sheet

```
backend/app/
  agents/          # 11 agents (0-10)
  llm/             # Claude client + 3-tier routing + prompt caching + JSON util
  voice/           # STT/TTS/pronunciation adapters + Korean L1 phoneme KB
  content/         # 5 domains × 15 curated scenarios + generated/ overlay
  contentgen/      # Agent 9 schema + validation
  diagnostic/      # CEFR placement probes + session store
  curriculum/      # LearningState + MasteryStore
  srs/             # FSRS-style scheduler + store
  feedback/        # ErrorReport + PronunciationFeedback + async runner
  analytics/       # Event log + aggregator
  affective/       # Motivation state + tone vocabulary
  assessment/      # 4-axis rubric + mastery threshold
  eval/            # Eval framework + adapters + golden cases
  api/             # FastAPI routers (one per resource)
  schemas/         # Pydantic request/response shapes
backend/scripts/   # CLI tools (contentgen, eval)
backend/tests/     # 134 unit tests
frontend/src/      # Vite React PWA
infra/             # docker-compose (postgres + redis)
docs/              # DEVELOPMENT_PLAN, AGENTS, SKILLS
```

## Conventions

- **Imports** at the top of the file, third-party before local, alphabetized
  within a group. `ruff` enforces.
- **Stores** are Protocols with an `InMemory*` Phase 1 implementation; the
  Postgres swap (Phase 2) is one class per store, no other code changes.
- **LLM calls** go through `app.deps.get_llm()`; never instantiate
  `ClaudeClient` directly. Test agents with the `FakeLLM` pattern.
- **Server-side gates** (e.g. `Curriculum.G1-G4`, `Assessment.is_mastery`)
  always wrap LLM output — they exist so the LLM cannot violate a
  pedagogical contract even when it drifts.
- **Korean** for learner-facing strings, **English** for system prompts +
  code. `ko_note`, `*_ko`, `rationale_ko` fields are Korean by convention.

## When in doubt

`make check` first. If it's green and the docs are updated for the new
behavior, you're good to PR.
