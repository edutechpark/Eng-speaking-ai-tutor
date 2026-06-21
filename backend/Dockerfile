# Backend image — multi-stage to keep the runtime layer small.
#
# Stage 1 (builder): install all deps into a venv we can copy whole.
# Stage 2 (runtime): slim base + just the venv + the app code.
#
# Runs uvicorn under a non-root user. Build with:
#   docker build -t tutor-backend:latest backend/

# ── Stage 1: builder ──────────────────────────────────────────────────
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

# Build deps needed for the wheels we don't get pre-built (cryptography for
# pywebpush, asyncpg if used in async path, azure-cognitiveservices-speech).
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential libssl-dev pkg-config && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Copy only the lock-relevant files first so deps cache survives code edits.
COPY pyproject.toml ./

# Self-contained venv; copied whole into the runtime stage.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install the project + every optional extra we ship with: voice (Deepgram/
# ElevenLabs/Azure), push (pywebpush), email (stdlib — no extras), persistence
# (sqlalchemy/asyncpg are in core deps).
COPY app ./app
RUN pip install -e ".[voice,push]"

# ── Stage 2: runtime ─────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

# Runtime libs the wheels link against — minimal set.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libssl3 ca-certificates curl && \
    rm -rf /var/lib/apt/lists/* && \
    useradd --create-home --uid 1000 tutor

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_ENV=prod

COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY --chown=tutor:tutor app ./app
COPY --chown=tutor:tutor scripts ./scripts
COPY --chown=tutor:tutor alembic ./alembic
COPY --chown=tutor:tutor alembic.ini ./alembic.ini

USER tutor
EXPOSE 8000

# Healthcheck hits /healthz — the same endpoint orchestrators use for
# readiness probes. Fast (< 100ms) and unauth.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://localhost:8000/healthz || exit 1

# 4 uvicorn workers — adjust upward for higher RPS targets. Stays in the
# foreground so the orchestrator owns the lifecycle.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
