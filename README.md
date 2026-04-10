# Screener

> A resume social validator that scores developer candidates against a transparent, evidence-backed rubric by cross-referencing their resume with public signals from GitHub, LinkedIn, and personal blogs.

Screener is designed for recruiters and hiring managers who want to separate **real builders** from **resume polish**. Upload a batch of resumes; Screener extracts skills and URLs, fetches public profiles, evaluates a 19-row scoring rubric, and ranks candidates with percentile-based gold / red flags — every point traceable back to the source that produced it.

**Tech stack:** FastAPI · RabbitMQ · PostgreSQL · React + TypeScript · Vite · Docker Compose

---

## Table of contents

- [Architecture](#architecture)
- [Quick start](#quick-start)
- [Creating your `.env`](#creating-your-env)
- [Features](#features)
- [Scoring rubric](#scoring-rubric)
- [Project layout](#project-layout)
- [API overview](#api-overview)
- [Development](#development)
- [Future optimizations](#future-optimizations)

---

## Architecture

```
          ┌────────┐    upload     ┌──────────────┐
          │ React  │──────────────▶│   FastAPI    │
          │  SPA   │◀──────────────│   (REST)     │
          └────────┘    JWT        └──────┬───────┘
                                          │ publish
                                          ▼
                                   ┌──────────────┐
                                   │   RabbitMQ   │
                                   └──────┬───────┘
                                          │ consume
               ┌──────────────┬───────────┼────────────┬──────────────┐
               ▼              ▼           ▼            ▼              ▼
         ┌──────────┐  ┌──────────┐ ┌──────────┐ ┌──────────┐  ┌──────────┐
         │  ingest  │─▶│   llm    │▶│  social  │▶│  score   │  │ circuit  │
         │  worker  │  │  worker  │ │  worker  │ │  worker  │  │  state   │
         └──────────┘  └──────────┘ └──────────┘ └──────────┘  └──────────┘
               │              │           │            │
               └──────────────┴─────┬─────┴────────────┘
                                    ▼
                            ┌──────────────┐
                            │  PostgreSQL  │
                            └──────────────┘
```

Every resume flows through four stages — **ingest → extract → enrich → score** — each one a separate worker that pulls from its own RabbitMQ queue. State transitions (`queued → ingested → extracted → enriched → scored`) are persisted in Postgres so the pipeline is resumable and observable.

**For the full design rationale — why RabbitMQ over Celery, why percentile-based badges, the scoring math, circuit-breaker behavior, and every component trade-off — see [ARCHITECTURE.md](./ARCHITECTURE.md).**

---

## Quick start

Prerequisites: **Docker** and **Docker Compose**.

```bash
# 1. Clone
git clone <your-repo-url> screener
cd screener

# 2. Create your .env from the sample (see next section)
cp .env.sample .env

# 3. Build & start every service
docker-compose up -d --build

# 4. Open the app
open http://localhost:5173
```

**Default login** (seeded automatically on first boot):

| Field    | Value                    |
|----------|--------------------------|
| Email    | `admin@screener.local`   |
| Password | `admin`                  |

> Change the seeded credentials in `backend/scripts/seed.py` before any real deployment.

### Service ports

| Service     | URL                             | Notes                        |
|-------------|---------------------------------|------------------------------|
| Frontend    | http://localhost:5173           | Vite dev server              |
| API         | http://localhost:8000           | FastAPI, `/docs` for Swagger |
| Postgres    | `localhost:5433`                | User/DB from `.env`          |
| RabbitMQ UI | http://localhost:15672          | `guest` / `guest`            |

---

## Creating your `.env`

Screener reads all secrets and runtime config from a single `.env` file at the repo root. A template is provided in [`.env.sample`](./.env.sample).

```bash
# 1. Copy the template
cp .env.sample .env

# 2. Edit the values that matter for your environment
$EDITOR .env
```

**Minimum you should change before any non-local use:**

| Variable            | Why                                                                                          |
|---------------------|----------------------------------------------------------------------------------------------|
| `POSTGRES_PASSWORD` | Default is `change-me` — replace with a strong password.                                     |
| `JWT_SECRET`        | Used to sign login tokens. Generate one with `openssl rand -hex 32`.                         |
| `GITHUB_TOKEN`      | Without it you get 60 GitHub API req/hr. With a PAT: 5,000 req/hr. Create at github.com/settings/tokens (scope: `public_repo`). |
| `LLM_PROVIDER`      | `mock` by default (deterministic fake extraction). Set to `gemini` and fill `GEMINI_API_KEY` for real LLM judgments. |

Everything else in `.env.sample` has sensible defaults for local development. After editing, restart the affected containers:

```bash
docker-compose up -d --force-recreate api worker-ingest worker-llm worker-social worker-score
```

---

## Features

- **Drag-and-drop batch upload** — PDF, DOCX, TXT. Files queue instantly, stages update live via 4s polling.
- **19-row transparent scoring rubric** — every point has a verdict (`REWARD` / `NEUTRAL` / `PENALIZE` / `UNAVAILABLE`), a source (`github` / `linkedin` / `blog` / `web`), and an evidence string.
- **Three scoring matrices** — Presence (20%), Developer Presence (50%), Skill Match (30%).
- **Percentile-based badges** — top 10% earn a `gold`, bottom 10% a `red`, and a hard-fail override kicks in when both `link_validity` and `presence_count` penalize (catching fabricated resumes).
- **Circuit breakers** on every external source — after 5 consecutive failures the source is marked `UNAVAILABLE` for 60s instead of cascading into stalled workers.
- **Drive-style UI** — sidebar navigation, clickable dashlet counters (Total / In Progress / Completed / Failed / Flagged), expandable row details with per-rule breakdowns grouped by matrix.
- **Pluggable LLM provider** — `mock` (no network calls, deterministic) or `gemini`. Add new providers by implementing the `LLMClient` protocol.
- **Pluggable evaluation flows** — the "developer" flow is one of many possible; swap in sales, design, or PM flows with their own rubric and hard-flag rules.

---

## Scoring rubric

All 19 rows live in `backend/app/flows/developer.py`. Each row is classified by its evaluation source:

| Matrix                 | Row                         | Weight | Source        | Verdict basis |
|------------------------|-----------------------------|:------:|---------------|---------------|
| Presence (20%)         | link_validity               |   1    | deterministic | HEAD/GET each URL |
|                        | presence_count              |   1    | deterministic | ≥2 personal platforms |
|                        | linkedin_experience_match   |   2    | llm           | Resume ↔ LinkedIn roles |
|                        | profile_completeness        |   1    | deterministic | bio + pic + headline |
| Developer Presence (50%) | original_repos            |   2    | deterministic | ≥50% non-fork |
|                        | activity_recency            |   1    | deterministic | <90d reward / >365d penalize |
|                        | contribution_frequency      |   1    | deterministic | ≥1 commit/month |
|                        | repo_quality                |   1    | llm           | Top repo inspection |
|                        | stars                       |   1    | deterministic | ≥10 total stars |
|                        | repo_diversity              |   1    | deterministic | ≥3 non-fork repos |
|                        | software_roles              |   2    | llm           | LinkedIn role classification |
|                        | experience_depth            |   1    | deterministic | LinkedIn yrs ≈ resume yrs ±1 |
|                        | authorship                  |   1    | llm           | Blog author matches candidate |
|                        | technical_depth             |   2    | llm           | Blog content judged |
| Skill Match (30%)      | exact_match                 |   2    | deterministic | Claimed ∩ GitHub languages |
|                        | similar_tech                |   1    | llm           | Semantic overlap |
|                        | depth_of_usage              |   2    | llm           | Skill used in real repos |
|                        | skills_listed               |   1    | deterministic | Claimed ∩ LinkedIn skills |
|                        | role_alignment              |   2    | llm           | Roles ↔ claimed skills |

See [ARCHITECTURE.md §Scoring Engine](./ARCHITECTURE.md#scoring-engine) for how weights, verdicts, and percentile assignment combine into a final score.

---

## Project layout

```
screener/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app factory
│   │   ├── config.py            # env-driven settings
│   │   ├── db.py                # SQLAlchemy session
│   │   ├── models.py            # ORM tables
│   │   ├── mq.py                # RabbitMQ connection helpers
│   │   ├── auth.py              # JWT + bcrypt
│   │   ├── circuit.py           # Postgres-backed circuit breakers
│   │   ├── routes/              # /auth, /resumes, /batches
│   │   ├── parsers/             # PDF, DOCX, TXT → raw text + URLs
│   │   ├── sources/             # github, linkedin, blog fetchers
│   │   ├── llm/                 # mock + gemini clients, prompt registry
│   │   ├── flows/               # DeveloperFlow + rubric rows
│   │   ├── scoring/             # engine, percentile, types
│   │   └── workers/             # ingest, llm, social, score consumers
│   ├── scripts/seed.py          # seeds admin user on first boot
│   ├── sql/init.sql             # schema bootstrap
│   └── tests/
├── frontend/
│   └── src/
│       ├── App.tsx              # view state + polling
│       ├── auth.tsx             # token context
│       ├── api.ts               # typed API client
│       ├── components/          # Sidebar, TopBar
│       └── pages/               # Login, UploadPage, HistoryPage
├── linkedin_fixtures/           # stub JSON payloads keyed by username
├── docker-compose.yml
├── .env.sample
├── README.md                    # you are here
└── ARCHITECTURE.md              # design decisions + rationale
```

---

## API overview

| Method | Path                         | Description                                     |
|--------|------------------------------|-------------------------------------------------|
| POST   | `/auth/login`                | OAuth2 password form → JWT                      |
| GET    | `/resumes`                   | List resumes (caller's view)                    |
| POST   | `/resumes`                   | Multipart upload (one or more files)            |
| GET    | `/resumes/{id}`              | Full detail: extraction, profiles, score, rules |
| GET    | `/batches/{batch_id}`        | Batch-level summary                             |

Full Swagger / OpenAPI at http://localhost:8000/docs once the API is running.

---

## Development

### Running tests (backend)

```bash
docker-compose exec api pytest
```

### Hot reload

Both frontend (Vite) and backend (Uvicorn) run with live reload when using `docker-compose up`. Source files are bind-mounted; edit-save works without rebuilding.

### Debugging the pipeline

```bash
# Watch a specific worker
docker-compose logs -f worker-score

# Inspect RabbitMQ queues
open http://localhost:15672        # guest / guest

# Query the database directly
docker-compose exec postgres psql -U screener -d screener
```

### Adding a new evaluation flow

1. Create `backend/app/flows/<name>.py` inheriting `EvaluationFlow`.
2. Declare `matrix_weights`, `rubric`, and optional `hard_flag_rules`.
3. Register it in `backend/app/flows/registry.py`.
4. Set `flow_id` on new resumes at upload time.

### Adding a new data source

1. Create `backend/app/sources/<name>.py` inheriting `Source`.
2. Implement `fetch(identifier: str) -> dict` — always raise `SourceUnavailable` rather than returning `None` for transient failures (the circuit breaker listens for this).
3. Register it in `backend/app/sources/registry.py`.
4. Reference its output in any new rubric row via `ctx["profiles_by_source"]["<name>"]`.

---

## Future optimizations

These are concrete, measurable wins — listed in rough order of impact.

### 1. Skill bucketing via DB queries instead of LLM

**Today:** `similar_tech`, `depth_of_usage`, and `role_alignment` each call the LLM once per resume to decide whether a claimed skill (e.g. `"react"`) groups with detected signals (e.g. `"JSX"`, `"Next.js"`). At scale that's 3 LLM calls × N resumes × latency + $.

**Proposal:** After enough resumes are scored, mine the LLM's own historical groupings into a `skill_cluster` table:

```sql
CREATE TABLE skill_cluster (
  canonical TEXT PRIMARY KEY,
  alias     TEXT NOT NULL,
  confidence NUMERIC,
  observed_count INTEGER
);
```

Populate from accepted LLM verdicts. At evaluation time, resolve skills via a single indexed query; only fall back to the LLM for tokens below a confidence threshold or not yet observed.

**Expected impact:** >80% reduction in LLM calls on the skill-match matrix, with identical verdicts on the common case (the long tail of skills is small and stable).

### 2. Per-user GitHub profile cache with TTL

**Today:** Every time a candidate is re-uploaded (which happens — recruiters screen the same person across roles), we pay ~4 GitHub API calls to re-fetch their public profile, repos, languages, and commit activity.

**Proposal:** Add a `github_profile_cache(username, payload JSONB, fetched_at)` table. Before calling the API, check for an entry fresher than a configurable TTL (e.g. 24h). On cache miss, fetch and upsert.

**Expected impact:** Repeat candidates become effectively free on the rate-limit budget; a 5,000 req/hr PAT stretches further, and cold-start batches finish faster because we hit cache for any candidate seen in the last day.

### 3. Parallel rubric evaluation per matrix

**Today:** The score worker walks the 19 rubric rows sequentially. The LLM rows block on network I/O; the deterministic rows block on nothing but still wait their turn.

**Proposal:** Group rows by source (GitHub-only, LinkedIn-only, Blog-only, deterministic) and dispatch them concurrently with `asyncio.gather`. The three matrices are independent — there's no data dependency between `repo_quality` and `role_alignment` — so the critical path drops to `max(source_latencies)` instead of `sum(…)`.

**Expected impact:** End-to-end scoring latency roughly halves for resumes with an active LLM provider, with no correctness change.

---

## License

Private use. Not licensed for redistribution.
