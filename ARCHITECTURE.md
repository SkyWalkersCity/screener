# Screener — System Architecture

This document explains **what** Screener is built out of and **why** each decision was made. It is meant as a design reference — if you are reading this to understand a trade-off or to extend the system, start with the component overview and drill into the sections you need.

---

## Table of contents

1. [Goals and non-goals](#1-goals-and-non-goals)
2. [System overview](#2-system-overview)
3. [Component inventory](#3-component-inventory)
4. [The pipeline](#4-the-pipeline)
5. [Data model](#5-data-model)
6. [Scoring engine](#6-scoring-engine)
7. [External sources and circuit breakers](#7-external-sources-and-circuit-breakers)
8. [LLM abstraction](#8-llm-abstraction)
9. [Frontend architecture](#9-frontend-architecture)
10. [Auth](#10-auth)
11. [Key trade-offs](#11-key-trade-offs)

---

## 1. Goals and non-goals

### Goals

- **Evidence-backed scoring.** Every point on a candidate's score must trace back to a specific external signal or deterministic rule. No black-box numbers.
- **Resilience to flaky third parties.** GitHub, blogs, and LinkedIn will fail. A transient GitHub 503 must not stall the queue or break the score — it must be surfaced as `UNAVAILABLE` on the affected rubric rows only.
- **Transparent rubric.** The rubric is the product. It must be inspectable by a recruiter without reading code: matrix, weight, verdict, source, evidence string.
- **Horizontally scalable workers.** Any stage can be scaled independently because each is its own RabbitMQ consumer.
- **Local-first developer experience.** One `docker-compose up` brings up everything, including a seeded admin account and mock LLM so there are no API-key prerequisites.

### Non-goals

- Real-time scoring under 1 second. Batch pipelines are expected to take seconds-to-minutes per resume, dominated by external API latency.
- A generic "applicant tracking system." Screener is strictly a validation/ranking layer.
- Scraping LinkedIn. LinkedIn forbids it. We use a fixture stub and rely on candidate-supplied data.

---

## 2. System overview

```
       ┌────────────┐                                  ┌──────────────────┐
       │  Browser   │                                  │  External sources │
       │  (React)   │                                  │ ─────────────────│
       └─────┬──────┘                                  │  · GitHub API    │
             │ REST + JWT                              │  · Blog HTTP     │
             ▼                                         │  · LinkedIn stub │
       ┌────────────┐     publish     ┌───────────┐    │  · HEAD checker  │
       │  FastAPI   │────────────────▶│  RabbitMQ │    └──────────────────┘
       │  (api)     │                 │  broker   │               ▲
       └─────┬──────┘                 └─────┬─────┘               │
             │ R/W                          │ consume             │ HTTP
             ▼                              ▼                     │
       ┌────────────┐         ┌──────────────────────────────┐    │
       │ PostgreSQL │◀───────▶│  Workers                     │────┘
       │            │         │  ingest · llm · social · score│
       └────────────┘         └──────────────────────────────┘
```

All arrows crossing the RabbitMQ boundary carry only a `resume_id` — the workers read full state from Postgres. This keeps messages small, immutable, and replayable: if a worker crashes mid-stage, the next consumer re-reads the current state and resumes.

---

## 3. Component inventory

| Component        | Tech                            | Why this choice                                                                                                                                                                               |
|------------------|---------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **API**          | FastAPI + Uvicorn               | Async I/O, automatic OpenAPI docs, first-class Pydantic validation for request/response. The scoring domain is CPU-light but I/O-heavy, so async fits.                                      |
| **Message broker** | RabbitMQ 3.13 (management)    | Durable queues, fanout/direct exchanges, management UI for debugging. Unlike Redis Streams, RabbitMQ has ack/nack + prefetch built in — critical for at-least-once delivery across workers.  |
| **DB**           | PostgreSQL 16                   | Relational rows for scores + JSONB for evidence blobs + ARRAY for URL lists. Gives us SQL analytics for free (e.g. "top 10% by percentile") without bolting on another store.                |
| **Workers**      | Plain Python + `pika`           | One Python module per stage; each spawns a `BlockingConnection` and consumes its queue. No Celery — see trade-offs below.                                                                     |
| **Frontend**     | React 18 + TypeScript + Vite    | Vite for fast HMR, TS for safety on the API contract, React for a flat SPA. No react-router: the app has only two views (Upload, History) and a login gate, so a simple `useState` suffices.|
| **Auth**         | OAuth2 password + JWT (HS256)   | Stateless, survives worker restarts, no server-side session store. bcrypt via `passlib` for password hashing.                                                                                |
| **Container**    | Docker Compose                  | One file to start everything. Backend services share a YAML anchor (`x-backend-common`) so env and volumes stay in sync.                                                                     |

---

## 4. The pipeline

A resume progresses through five distinct states persisted on the `resumes.status` column:

```
queued ──▶ ingested ──▶ extracted ──▶ enriched ──▶ scored
                                                  └──▶ failed (terminal)
```

Each transition is driven by a dedicated worker that consumes from a named queue and publishes to the next queue on success:

| Stage        | Worker          | Queue               | What it does                                                                                                                    |
|--------------|-----------------|---------------------|---------------------------------------------------------------------------------------------------------------------------------|
| **Ingest**   | `worker-ingest` | `q.ingest`          | Reads the uploaded file, runs a parser (PDF / DOCX / TXT), extracts raw text and URL list. Persists to `resumes.raw_text`.      |
| **Extract**  | `worker-llm`    | `q.extract`         | Runs the LLM (mock or Gemini) to extract structured skills, experience, projects. Persists to `resume_extractions`.             |
| **Enrich**   | `worker-social` | `q.enrich`          | For each personal URL, fetches the corresponding source (GitHub / LinkedIn fixture / blog) and writes to `social_profiles`.     |
| **Score**    | `worker-score`  | `q.score`           | Runs the flow's 19 rubric rows, computes matrix scores, applies hard-flag rules, writes to `resume_scores`.                     |
| **Rank**     | `worker-score`  | (same worker)       | After each score, recomputes percentiles across all scored resumes and assigns gold/red badges.                                 |

### Why one queue per stage

A single shared queue would force every worker container to know about every stage. Per-stage queues give us:

- **Independent scaling.** If LLM calls are the bottleneck, we scale `worker-llm` to 4 replicas without touching anything else.
- **Backpressure isolation.** A slow blog fetcher can't starve the ingest pipeline.
- **Simple retries.** Each stage has its own dead-letter policy and its own `job_state` row.

### State is in Postgres, not in messages

Messages carry only the `resume_id`. This means:

- A worker never has stale data: it re-reads the row before running.
- Retries are idempotent — re-processing the same message just recomputes the stage from current state.
- Debugging is trivial: the row is the source of truth; the queue is just a work signal.

---

## 5. Data model

All tables live in `backend/app/models.py`.

| Table                   | Purpose                                                                                           | Interesting columns                                                                                                         |
|-------------------------|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------|
| `users`                 | Auth.                                                                                             | `email` UNIQUE, `password_hash` (bcrypt)                                                                                   |
| `resumes`               | Uploaded file + pipeline state.                                                                   | `status` (state machine), `flow_id` (swap rubric per role), `parsed_urls` (Postgres ARRAY), `upload_batch` (UUID groups)   |
| `resume_extractions`    | LLM output: structured skills, experience, projects, validated URLs.                              | `skills` ARRAY, `experience` JSONB, `validated_urls` JSONB (with `owned_by_candidate` flag per URL)                        |
| `social_profiles`       | One row per (resume, source) tuple.                                                                | `status` ∈ (`ok`, `missing`, `unavailable`), `raw_payload` JSONB, `error_reason`                                            |
| `resume_scores`         | Final output.                                                                                     | `presence_score`, `developer_score`, `skill_score`, `total`, `breakdown` JSONB, `percentile`, `gold_badge`, `red_flag`, `hard_red_flag` |
| `job_state`             | Per-(resume, stage) retry log.                                                                    | `status` ∈ (`pending`, `running`, `ok`, `retrying`, `failed`, `circuit_open`), `attempts`, `last_error`                     |
| `circuit_state`         | Per-source circuit breaker.                                                                       | `state` ∈ (`closed`, `open`, `half_open`), `failure_count`, `opened_at`                                                    |

### Why JSONB for extraction and profiles

The external signal shapes vary wildly across sources and change as we add rules. A strict schema would mean a migration every time we surface a new GitHub field. JSONB lets us:

- Store the raw response verbatim for debuggability.
- Add new rubric rows that read new fields without any schema change.
- Still query nested keys from SQL (`raw_payload->>'total_stars'`) when we need to.

The flip side — we lose some type safety — is mitigated by Pydantic models at the API boundary and defensive `.get()` calls inside flow row functions.

### Why percentile and badges are denormalized onto `resume_scores`

They are derived, yes, but they change rarely (only on new inserts) and they're read on every list request. Storing them as columns means the list endpoint is one indexed query, and the UI doesn't need to run windowing logic.

---

## 6. Scoring engine

### The rubric abstraction

A rubric is a list of `RubricRow` objects. Each row has:

```python
RubricRow(
    row_id="exact_match",        # stable identifier
    matrix="skill_match",         # one of presence / developer_presence / skill_match
    weight=2,                     # relative importance within matrix
    source="deterministic",       # deterministic or llm (for observability)
    evaluator=r_exact_match,      # a (ctx) -> RowResult function
)
```

The flow's `matrix_weights` assigns each matrix its share of the final 100-point score. For `DeveloperFlow`: Presence 20%, Developer Presence 50%, Skill Match 30%.

### Verdicts and points

Every row returns one of four verdicts:

| Verdict       | Points awarded (relative to weight)                                                                                  |
|---------------|----------------------------------------------------------------------------------------------------------------------|
| `REWARD`      | Full positive weight.                                                                                                |
| `NEUTRAL`     | Zero — neither rewarded nor penalized.                                                                                |
| `PENALIZE`    | Full negative weight.                                                                                                 |
| `UNAVAILABLE` | Zero, but tagged so the UI can show "couldn't evaluate" rather than misleading the recruiter.                         |

The per-matrix score is the **sum of points** within that matrix normalized against **the maximum possible points** for that matrix (i.e. every row scoring `REWARD`). This gives a stable 0–100 per matrix, then matrix scores are weighted and summed for the total.

### Hard red flags

Some combinations are disqualifying regardless of the percentile outcome. `DeveloperFlow` declares one:

```python
HardFlagRule(
    "broken_links_and_zero_presence",
    lambda rows: link_validity.verdict == PENALIZE
              and presence_count.verdict == PENALIZE,
)
```

Rationale: if every URL on the resume is broken **and** no personal platform is found, the resume is almost certainly fabricated. When a hard flag fires, `hard_red_flag=True` is written and the scoring engine forces `red_flag=True` and `gold_badge=False` **regardless of the total score**. This is enforced centrally in `backend/app/scoring/percentile.py` to prevent the badge-conflict bug where a resume's total score could earn a gold while the hard flag forces a red.

### Percentile-based badges

Absolute thresholds ("score > 80 = gold") are brittle — they shift with every rubric change. Instead, badges are percentile-based:

- **Gold:** top 10% of all scored resumes in the system.
- **Red:** bottom 10%.
- **Hard red flag:** overrides both (see above).

Every time a new resume finishes scoring, the percentile worker re-ranks all rows and updates the three denormalized columns. On small N (<10 resumes), the percentile degenerates to rank — this is acceptable for a tool where early uploads are either onboarding or test fixtures.

---

## 7. External sources and circuit breakers

Sources live in `backend/app/sources/` and all implement the `Source` protocol:

```python
class Source(Protocol):
    name: str
    def fetch(self, identifier: str) -> dict: ...
```

| Source     | Implementation                                                        | Why                                                              |
|------------|-----------------------------------------------------------------------|-------------------------------------------------------------------|
| `github`   | Real calls to `api.github.com` (public endpoints + optional PAT).     | GitHub's public API is rate-limited but reliable and well documented. |
| `blog`     | Real `httpx` fetch + simple HTML extraction.                          | Personal blogs are low-volume; a single GET is enough per blog.  |
| `linkedin` | **Fixture stub** — reads JSON from `linkedin_fixtures/<username>.json`. | Scraping LinkedIn is forbidden; their partner API is gated. A fixture is a deliberate architectural decision, not a shortcut. |
| `web`      | `httpx` HEAD + GET for link validity.                                 | Cheapest way to detect broken URLs.                              |

### Circuit breakers

Each source is wrapped in a Postgres-backed circuit breaker (`app/circuit.py`). The breaker has three states:

```
          failures ≥ threshold                 cool-off elapsed
closed ──────────────────────▶ open ───────────────────────────▶ half_open
  ▲                                                                    │
  │                                              success               │
  └────────────────────────────────────────────────────────────────────┘
```

- **closed:** normal operation.
- **open:** subsequent calls skip the network and immediately return `SourceUnavailable`. Rubric rows that depend on this source emit `UNAVAILABLE` instead of `PENALIZE`.
- **half_open:** after `CB_OPEN_SECONDS`, let one request through. If it succeeds, close the circuit; on failure, re-open.

### Why Postgres-backed, not in-memory

There are four worker containers, and each may call the same source. An in-memory breaker would live per-process, so a global outage would trip all of them independently and each would independently retry. A shared table gives us a single source of truth: once `github` is open, every worker sees it open on the next call.

### Why `UNAVAILABLE` instead of `PENALIZE`

A penalty for something we couldn't check is unfair and silently miscalibrates the score. The `UNAVAILABLE` verdict is a first-class citizen precisely so the UI can render "we tried to check this, we couldn't" and the recruiter can make an informed call. The score math treats `UNAVAILABLE` as zero points, which shrinks the effective weight of the affected matrix but does not punish the candidate for an external outage.

---

## 8. LLM abstraction

The rubric deliberately mixes deterministic and LLM-backed rows. Deterministic rows (e.g. `exact_match`, `stars`, `contribution_frequency`) produce identical verdicts on every run; LLM rows (e.g. `similar_tech`, `role_alignment`) handle the fuzzy cases where semantic judgment matters.

The `LLMClient` protocol (`app/llm/client.py`) exposes one method:

```python
def judge(self, prompt_id: str, variables: dict) -> LLMVerdict: ...
```

Two implementations ship:

- **`MockLLMClient`** — hash-based pseudo-verdicts. Fully deterministic, zero network calls. Set `LLM_PROVIDER=mock`. This is the default so the app works offline.
- **`GeminiLLMClient`** — calls Gemini via `google-generativeai`. Set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY`.

Adding a new provider is a matter of implementing the protocol and registering it in the provider switch — no flow code changes.

### Why a protocol, not a direct SDK call

The rubric rows shouldn't care whether the verdict came from Gemini, GPT, or a local model. If we commit to one SDK in the row functions, swapping providers is a cross-cutting change. With the protocol, the provider is a `config.py` knob.

---

## 9. Frontend architecture

The frontend is intentionally flat.

```
App.tsx
  ├── TopBar           (logo + sign-out)
  └── app-layout
        ├── Sidebar    (Upload / History nav)
        └── main-content
              ├── UploadPage   (5 clickable dashlets + inline upload zone)
              └── HistoryPage  (tabs + table + expandable per-resume detail)
```

- **Single source of truth:** `App.tsx` owns the resume list and detail cache. Both pages receive the same props. When a resume's status changes, both pages see it on the next poll tick without coordination.
- **No router:** two views + login gate = `useState<View>`. A router would add a dependency and a mental tax for no benefit.
- **Polling, not WebSockets:** a 4-second poll covers the UX need (resumes finish in tens of seconds, not milliseconds), and removes the bidirectional connection management cost. If we need sub-second updates later, swap `useInterval` for a WebSocket subscription — the props interface doesn't change.
- **Detail pre-fetch:** as soon as a resume enters `scored`, `App.tsx` pre-fetches its full detail so dashlet counts (e.g. "Flagged") and badge pills are accurate immediately, without a second round trip when the user clicks through.

### UI design language

Google Drive: flat white surfaces, 240px sidebar with blue pill highlight on the active item, clickable dashlets that lift on hover, one typographic accent color (Drive blue `#1a73e8`). No shadows where a border works, no border where whitespace works.

---

## 10. Auth

- Login form POSTs `{username, password}` to `/auth/login` (OAuth2 password flow).
- Backend verifies the `users.password_hash` via bcrypt.
- On success: returns a JWT signed with `JWT_SECRET` (HS256), expiring after `JWT_EXPIRE_MINUTES`.
- Frontend stores the JWT in localStorage and attaches it as `Authorization: Bearer <token>` on every API call.
- Protected routes depend on a FastAPI dependency (`get_current_user`) that decodes the JWT and loads the user row.

Password hashing uses bcrypt (`passlib[bcrypt]`). Passwords never leave the API container.

The seeded admin user (`admin@screener.local` / `admin`) is created on first boot by `scripts/seed.py`. **This is for local development only — change it before any real deployment.**

---

## 11. Key trade-offs

### Plain Python workers, not Celery

We chose raw `pika` consumers because:

- Celery's feature set (periodic tasks, chords, complex routing) is more than we need.
- Our workers are straightforward: one queue in, one state transition, one queue out. A 40-line `while channel.basic_consume(...)` loop is more readable than the Celery abstraction for this shape.
- We keep a single dependency (`pika`) instead of Celery + Redis/Kombu.

If retries get complex enough to warrant Celery's backoff primitives, migrating is mechanical: the message shape (`{"resume_id": ...}`) is trivial.

### Mock LLM as default

Shipping with `LLM_PROVIDER=mock` means a new contributor can `docker-compose up` and see the full pipeline work end-to-end without signing up for Gemini. The trade-off is that extraction quality on mock is deliberately poor (fake skills, fake experience dates). This is called out in the UI via the `source: llm` label on each rule and in the README's configuration section.

### Percentile badges instead of absolute thresholds

Absolute thresholds (`total >= 80 ⇒ gold`) are deceptively simple until you change a rubric weight — suddenly yesterday's gold candidate is today's silver with no real change in quality. Percentile-based badges move with the population, so rubric iteration doesn't silently invalidate historical rankings. The cost is that with a small dataset, percentiles are noisy; we accept this for the guarantee that the metric is always interpretable as "top X% in our dataset."

### LinkedIn fixtures instead of scraping

LinkedIn's terms prohibit scraping and their official partner APIs require enterprise approval. Rather than ship code that would need to be ripped out for any real deployment, we use a fixture directory keyed by username. This is an honest architectural decision: the fixture is the extension point. If an organization has legitimate LinkedIn API access, they can swap `app/sources/linkedin.py` for a real client and every downstream rubric row works unchanged.

### Polling instead of WebSockets

Resumes finish in seconds-to-minutes; a 4-second poll is indistinguishable from a push for this UX. WebSockets would introduce reconnect logic, per-user subscription management, and a state-reconciliation edge case on reconnect — none of which is worth paying for at the current scale. If we need sub-second updates for very long batches, the path is clear: a single WebSocket endpoint that broadcasts resume status changes, consumed by `App.tsx` in place of the polling `useEffect`.
