# Canonical commands. Mirrors the CI workflow so "passes locally" => "passes CI".
# Run `make help` for the menu.

.DEFAULT_GOAL := help
.PHONY: help test eval eval-live lint typecheck check \
        dev-backend dev-frontend frontend-install frontend-build \
        backend-install infra-up infra-down contentgen-list eval-list

PY ?= python3

help:
	@echo "Targets:"
	@echo "  make check            # the full CI gate locally (lint + tests + eval + py_compile)"
	@echo "  make test             # 134 unit tests (stdlib-only, ~0.1s)"
	@echo "  make eval             # 12 LLM eval golden cases in replay mode"
	@echo "  make eval-live        # eval against the real Claude API (needs ANTHROPIC_API_KEY)"
	@echo "  make lint             # ruff check"
	@echo "  make typecheck        # frontend tsc --noEmit"
	@echo ""
	@echo "  make dev-backend      # uvicorn app.main:app --reload (port 8000)"
	@echo "  make dev-frontend     # vite dev server     (port 5173)"
	@echo "  make backend-install  # pip install -e backend[dev]"
	@echo "  make frontend-install # npm install in frontend/"
	@echo ""
	@echo "  make infra-up         # docker compose up -d  (postgres + redis)"
	@echo "  make infra-down       # docker compose down"
	@echo ""
	@echo "  make db-migrate       # alembic upgrade head"
	@echo "  make db-rollback      # alembic downgrade -1"
	@echo "  make db-current       # show applied revision"
	@echo "  make db-history       # full migration history"
	@echo "  make db-revision M=\"...\"  # autogenerate a new migration"
	@echo ""
	@echo "  make eval-list        # list eval cases by agent/tag"
	@echo "  make contentgen-list  # list generated content batches (Agent 9)"
	@echo "  make metrics          # cohort KPI snapshot (beta validation)"
	@echo "  make metrics-json     # same, JSON-line for piping"
	@echo ""
	@echo "  make docker-build     # build backend + frontend images"
	@echo "  make docker-up        # bring up prod stack (backend+db+push+frontend)"
	@echo "  make docker-down      # stop prod stack"
	@echo "  make docker-logs      # tail logs"

# ── CI-equivalent local gate ─────────────────────────────────────────
check: lint test eval
	@cd backend && $(PY) -m py_compile $$(find app scripts tests -name '*.py')
	@echo "✅ all CI gates passed locally"

# ── Backend tests / eval / lint ──────────────────────────────────────
test:
	cd backend && $(PY) -m unittest

eval:
	cd backend && $(PY) -m scripts.eval run

eval-live:
	cd backend && $(PY) -m scripts.eval run --live

lint:
	cd backend && $(PY) -m ruff check app scripts tests

eval-list:
	cd backend && $(PY) -m scripts.eval list

contentgen-list:
	cd backend && $(PY) -m scripts.contentgen list

metrics:
	cd backend && $(PY) -m scripts.metrics

metrics-json:
	cd backend && $(PY) -m scripts.metrics --json

# ── Production stack (docker compose) ────────────────────────────────
docker-build:
	docker build -t tutor-backend:latest backend/
	docker build -t tutor-frontend:latest frontend/

docker-up:
	docker compose -f infra/docker-compose.prod.yml --env-file .env up -d

docker-down:
	docker compose -f infra/docker-compose.prod.yml down

docker-logs:
	docker compose -f infra/docker-compose.prod.yml logs -f --tail=100

# ── Dev servers ──────────────────────────────────────────────────────
dev-backend:
	cd backend && uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

# ── Install ──────────────────────────────────────────────────────────
backend-install:
	cd backend && $(PY) -m pip install -e ".[dev]"

frontend-install:
	cd frontend && npm install

frontend-build:
	cd frontend && npm run build

# ── Frontend typecheck ───────────────────────────────────────────────
typecheck:
	cd frontend && npx tsc -b --noEmit

# ── Infrastructure ───────────────────────────────────────────────────
infra-up:
	docker compose -f infra/docker-compose.yml up -d

infra-down:
	docker compose -f infra/docker-compose.yml down

# ── Database migrations (Alembic) ────────────────────────────────────
# All targets cd into backend/ so alembic finds alembic.ini in cwd.
db-migrate:        ## Apply pending migrations (upgrade head)
	cd backend && alembic upgrade head

db-rollback:       ## Roll back one migration
	cd backend && alembic downgrade -1

db-current:        ## Show currently-applied revision
	cd backend && alembic current

db-history:        ## Show migration history
	cd backend && alembic history --verbose

# Usage:  make db-revision M="add learner streak"
db-revision:       ## Autogenerate a new migration from model diffs
	cd backend && alembic revision --autogenerate -m "$(M)"
