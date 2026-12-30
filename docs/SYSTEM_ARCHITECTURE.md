# Futurescape — System Architecture

## 1. High-Level Architecture

Futurescape uses a **modular monolith + isolated background worker** architecture for Phase 1–2, avoiding premature microservices while preserving clean service boundaries for future extraction.

```mermaid
flowchart LR
    Web["apps/web (Next.js + TS)"] -->|HTTPS + Bearer JWT / Firebase ID Token| API["apps/api (FastAPI Modular Monolith)"]
    API --> DB[("PostgreSQL (Dev: SQLite WAL)")]
    API --> Redis[("Redis (Queue, Cache, Rate Limits)")]
    API --> Store[("Private Object Storage (S3/MinIO or Local)")]
    API --> Copilot["AI Copilot Service (Provider-Agnostic + Typed Tools)"]
    Redis --> Worker["apps/worker (Isolated Simulation Worker)"]
    DB -.->|Dev Fallback Queue| Worker
    Worker --> Engine["Deterministic + Monte Carlo + Sensitivity Engine"]
    Worker --> Store
    Worker --> DB
```

## 2. Monorepo Layout

- `apps/web`: Next.js App Router, TypeScript, Tailwind CSS, TanStack Query, React Flow (model dependency graph), Recharts (interactive time-series, P10/P50/P90 bands, histograms, sensitivity tornado).
- `apps/api`: FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic migrations, safe AST expression parser, data profiler, simulation engine, PDF/CSV report generator, AI decision copilot, RBAC, audit logging.
- `apps/worker`: Separate worker process consuming queued simulation jobs (Redis list/BRPOP in production, DB poll fallback in local dev) with idempotency, timeouts, cancellation polling, and structured run logs.
- `packages/contracts`: Shared JSON contracts, role matrix, run lifecycle enums, and simulation template definitions.
- `infra`: Docker Compose (`postgres`, `redis`, `minio`, `api`, `worker`, `web`).
- `docs`: PRD, architecture, data model, threat model, equations, decisions, security review, and runbooks.

## 3. Simulation Run Lifecycle

```text
CREATED -> VALIDATING -> QUEUED -> RUNNING -> AGGREGATING -> SUCCEEDED
```

Failure / cancellation paths:
- `VALIDATION_FAILED`: schema, unit, range, cycle, or constraint validation failed.
- `FAILED`: unexpected engine or worker error (with structured error code).
- `CANCEL_REQUESTED` -> `CANCELLED`: user or admin cancelled queued/running job.
- `TIMED_OUT`: wall-clock execution limit exceeded.

Every run persists:
- `id`, `organization_id`, `project_id`, `model_version_id`, `scenario_snapshot_id`, `dataset_version_id`
- `engine_version`, `random_seed`, `run_type` (`deterministic`, `monte_carlo`, `sensitivity`, `sweep`)
- `iterations`, `config_json`, `metrics_summary_json`, `result_artifact_key`
- `idempotency_key`, `started_at`, `finished_at`, `error_code`, `error_message`, `logs_json`

Workers are **idempotent**: retrying a run with status `SUCCEEDED` or `CANCELLED` is a no-op and never overwrites completed artifacts.

## 4. Security Boundaries

1. **Identity & Authorization Boundary:** Every `/v1/*` request verifies the bearer token (local HS256 JWT or Firebase Admin ID token when configured), resolves the internal `users` row, rejects disabled/revoked sessions, and enforces `organization_members` / `project_members` RBAC on the server.
2. **Untrusted Upload Boundary:** CSV/XLSX uploads are size-, row-, column-, extension-, MIME-, and magic-byte validated before being stored under random UUID keys in private storage and parsed inside constrained routines.
3. **Simulation Sandbox Boundary:** User-defined formulas are parsed and evaluated via a strict AST whitelist (no `eval`, `exec`, attribute access, imports, or lambdas). Worker containers run with CPU/memory/timeout limits and disabled outbound network access in Docker Compose.
4. **AI Tool Boundary:** The AI Decision Copilot can only invoke allowlisted typed backend tools (`profile_dataset`, `draft_model_spec`, `validate_model`, `suggest_scenarios`, `run_simulation`, `explain_run`, `create_decision_brief`) scoped to the authenticated user's authorized org and project. Prompt-injection patterns in uploaded content are neutralized/flagged and separated from system instructions.
