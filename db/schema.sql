-- 영어 회화 마스터 AI 튜터 — 데이터 스키마 (Phase 0)
-- Postgres 15+ with pgvector. Mirrors DEVELOPMENT_PLAN.md §9.
-- Apply: psql "$DATABASE_URL" -f db/schema.sql

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ── Learner ──────────────────────────────────────────────────────────
CREATE TABLE learner (
    id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email             TEXT UNIQUE NOT NULL,
    native_language   TEXT NOT NULL DEFAULT 'ko',
    cefr_overall      TEXT NOT NULL DEFAULT 'A1',
    cefr_skills       JSONB NOT NULL DEFAULT '{}',     -- {vocab,grammar,fluency,pronunciation}
    goal              TEXT,
    affective_tone    TEXT NOT NULL DEFAULT 'ok',      -- ok | anxious | confident
    streak_days       INT  NOT NULL DEFAULT 0,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── Curriculum content ───────────────────────────────────────────────
CREATE TABLE domain (
    number  INT PRIMARY KEY,                 -- 1..5
    name    TEXT NOT NULL
);

CREATE TABLE scenario (
    id            TEXT PRIMARY KEY,          -- e.g. 'd1_first_meeting'
    domain        INT NOT NULL REFERENCES domain(number),
    title         TEXT NOT NULL,
    cefr_target   TEXT NOT NULL,
    ai_role       TEXT NOT NULL,
    can_do        TEXT NOT NULL,
    opening_line  TEXT NOT NULL
);

CREATE TABLE cando (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    domain      INT NOT NULL REFERENCES domain(number),
    cefr        TEXT NOT NULL,
    statement   TEXT NOT NULL                -- "체크인·주문·문제상황을 해결할 수 있다"
);

CREATE TABLE expression_pack (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    scenario_id TEXT NOT NULL REFERENCES scenario(id),
    expression  TEXT NOT NULL,
    embedding   vector(1024)                 -- for RAG / similar-expression retrieval
);

-- ── Sessions & utterances ────────────────────────────────────────────
CREATE TABLE session (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    learner_id    UUID NOT NULL REFERENCES learner(id),
    scenario_id   TEXT NOT NULL REFERENCES scenario(id),
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at      TIMESTAMPTZ,
    turn_count    INT NOT NULL DEFAULT 0,
    score_summary JSONB                       -- fluency/accuracy/pronunciation rollup
);

CREATE TABLE utterance (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id      UUID NOT NULL REFERENCES session(id),
    speaker         TEXT NOT NULL,            -- 'learner' | 'tutor'
    text            TEXT NOT NULL,
    stt_confidence  REAL,
    pronunciation   JSONB,                    -- PronunciationScore snapshot
    audio_ref       TEXT,                     -- object-storage key
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE error_event (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    utterance_id  UUID NOT NULL REFERENCES utterance(id),
    error_type    TEXT NOT NULL,              -- tense | article | word_choice | ...
    span          TEXT,
    correction    TEXT,
    feedback_mode TEXT,                        -- implicit_recast | explicit
    severity      TEXT
);

-- ── Spaced repetition (FSRS state per expression, per learner) ────────
CREATE TABLE srs_item (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    learner_id    UUID NOT NULL REFERENCES learner(id),
    expression    TEXT NOT NULL,
    stability     REAL NOT NULL DEFAULT 0,
    difficulty    REAL NOT NULL DEFAULT 0,
    reps          INT  NOT NULL DEFAULT 0,
    due_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (learner_id, expression)
);
CREATE INDEX idx_srs_due ON srs_item (learner_id, due_at);

-- ── Mastery & analytics ──────────────────────────────────────────────
CREATE TABLE mastery_record (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    learner_id  UUID NOT NULL REFERENCES learner(id),
    cando_id    UUID NOT NULL REFERENCES cando(id),
    scores      JSONB NOT NULL,               -- {task,accuracy,fluency,pronunciation}
    mastered    BOOLEAN NOT NULL DEFAULT false,
    judged_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE analytics_event (
    id          BIGSERIAL PRIMARY KEY,
    learner_id  UUID REFERENCES learner(id),
    session_id  UUID REFERENCES session(id),
    event_type  TEXT NOT NULL,
    payload     JSONB NOT NULL DEFAULT '{}',
    ts          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_analytics_learner_ts ON analytics_event (learner_id, ts);
