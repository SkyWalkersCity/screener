-- Schema for the Resume Social Validator.
-- See plan.md §6.

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE IF NOT EXISTS users (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email           TEXT UNIQUE NOT NULL,
    password_hash   TEXT NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS resumes (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    uploaded_at     TIMESTAMPTZ DEFAULT now(),
    uploader_id     UUID REFERENCES users(id),
    upload_batch    UUID,
    flow_id         TEXT DEFAULT 'developer',
    filename        TEXT,
    status          TEXT DEFAULT 'queued',
    raw_text        TEXT,
    parsed_urls     TEXT[] DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_resumes_batch ON resumes(upload_batch);
CREATE INDEX IF NOT EXISTS idx_resumes_status ON resumes(status);

CREATE TABLE IF NOT EXISTS resume_extractions (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    resume_id       UUID UNIQUE REFERENCES resumes(id),
    skills          TEXT[] DEFAULT '{}',
    experience      JSONB DEFAULT '[]'::jsonb,
    projects        JSONB DEFAULT '[]'::jsonb,
    validated_urls  JSONB DEFAULT '[]'::jsonb,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS social_profiles (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    resume_id       UUID REFERENCES resumes(id),
    source          TEXT,
    status          TEXT,
    raw_payload     JSONB DEFAULT '{}'::jsonb,
    fetched_at      TIMESTAMPTZ DEFAULT now(),
    error_reason    TEXT
);
CREATE INDEX IF NOT EXISTS idx_social_resume ON social_profiles(resume_id);

CREATE TABLE IF NOT EXISTS resume_scores (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    resume_id       UUID UNIQUE REFERENCES resumes(id),
    presence_score  NUMERIC,
    developer_score NUMERIC,
    skill_score     NUMERIC,
    total           NUMERIC,
    breakdown       JSONB DEFAULT '[]'::jsonb,
    percentile      NUMERIC,
    gold_badge      BOOLEAN DEFAULT false,
    red_flag        BOOLEAN DEFAULT false,
    hard_red_flag   BOOLEAN DEFAULT false,
    scored_at       TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS job_state (
    resume_id       UUID,
    stage           TEXT,
    status          TEXT,
    attempts        INT DEFAULT 0,
    last_error      TEXT,
    updated_at      TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (resume_id, stage)
);

CREATE TABLE IF NOT EXISTS circuit_state (
    name            TEXT PRIMARY KEY,
    state           TEXT DEFAULT 'closed',
    failure_count   INT DEFAULT 0,
    opened_at       TIMESTAMPTZ,
    updated_at      TIMESTAMPTZ DEFAULT now()
);

-- Seed user is created at runtime by `python -m scripts.seed` (see docker-compose api command).
-- This avoids hardcoding a bcrypt hash that may not match across environments.
