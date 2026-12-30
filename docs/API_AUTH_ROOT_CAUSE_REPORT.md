# Futurescape — API, Database & Authentication Root Cause Report

**Investigation Date:** 2026-12-24  
**Scope:** Full frontend (`apps/web`), backend (`apps/api`), worker (`apps/worker`), database (`SQLite`/`PostgreSQL`), Docker (`infra/docker-compose.yml`), environment configuration, Stripe key, and AWS S3 integration.

## 1. Frameworks & Live Runtime Map

| Layer | Technology | Live Status at Investigation |
|---|---|---|
| Frontend | Next.js 15 + React 19 + TypeScript + Tailwind CSS | Running on `http://localhost:3001` (PID `17624`) |
| Unrelated App on Port `3000` | `D:\AI-for-Bharat-main` (Next.js) | Occupying port `3000` (PID `2504`) — returns `404` on `/signup` |
| Backend API | FastAPI + SQLAlchemy 2.0 + Pydantic v2 (Python 3.11) | Running on `http://127.0.0.1:8000` (PID `22636`) |
| Active Database | SQLite WAL (`d:/Futurescape/data/futurescape.db`) | Connected & accepting queries (`SELECT 1` -> `1`) |
| PostgreSQL / Redis | Optional in local dev; required in Docker Compose | Not installed/running locally |
| Authentication | Local `scrypt` password hashing + HS256 JWT + `jti` revocation (+ optional Firebase Admin hook) | Working end-to-end |

## 2. Exact Root Causes Discovered

| # | Issue | Root Cause | Impact | Fix Applied |
|---|---|---|---|---|
| RC-1 | Browser signup showed `"Cannot reach the Futurescape API server"` | Port `3000` was occupied by an unrelated project (`D:\AI-for-Bharat-main`), forcing Futurescape Next.js onto `http://localhost:3001`, while `CORS_ORIGINS` only allowed port `3000`. | Browser CORS preflight blocked `POST /v1/auth/signup` and all API calls from `http://localhost:3001`. | Added `http://localhost:3001,http://127.0.0.1:3001` to `CORS_ORIGINS` (`.env`, `.env.example`, `config.py`). |
| RC-2 | Stripe key misassigned to webhook secret variable | A Stripe **secret API key** (`sk_test_...`) was supplied under `STRIPE_WEBHOOK_SECRET`, which is meant for Stripe **webhook signing secrets** (`whsec_...`). | Webhook HMAC signature verification would fail, and Stripe API calls would have no secret key. | Moved key to `STRIPE_SECRET_KEY`, kept `STRIPE_WEBHOOK_SECRET` separate for `whsec_...`, and added live Stripe API connectivity check. |
| RC-3 | `apps/api/app/core/storage.py` lacked real `boto3` S3 backend | Only local filesystem storage was implemented; `STORAGE_BACKEND=s3` in `docker-compose.yml` had no S3 client, presigned URL generation, or bucket health check. | S3 uploads/downloads and `docker-compose` MinIO/S3 mode would not persist to S3. | Implemented full `boto3` private-bucket S3 backend with SSE-AES256, org/project prefixes, presigned URLs, secure delete, and `head_bucket` health check. |
| RC-4 | Docker Compose worker network isolation bug | `worker` attached only to `worker_internal`, while `postgres`, `redis`, and `minio` attached only to `default`. | In Docker Compose, `worker` could not resolve or connect to Postgres, Redis, or MinIO. | Connected `postgres`, `redis`, `minio`, `api`, and `worker` on `worker_internal` (internal-only) while exposing `api` and `web` on `default`. Added `healthcheck` on `api` and `restart: unless-stopped` policies. |
| RC-5 | Missing `GET /api/health` endpoint | Only `GET /health` existed without Redis/S3/Stripe status reporting. | Callers expecting `/api/health` got `404`. | Added `GET /api/health` returning live backend, DB, Redis, S3/storage, version, and availability statuses. |
| RC-6 | Missing Alembic migration script | `apps/api/alembic/versions/` was empty; schema relied solely on `Base.metadata.create_all()`. | No reproducible versioned migration history for staging/production deploys. | Added initial migration script (`0001_initial_schema.py`). |
| RC-7 | Missing `psycopg[binary]` & `boto3` in `requirements.txt` | Neither PostgreSQL driver nor AWS SDK was declared. | Docker Compose Postgres and AWS S3 modes failed on import. | Added `boto3` and `psycopg[binary]` to `requirements.txt`. |
| RC-8 | Generic frontend connection error & session clearing | Transient network error on `/v1/auth/me` cleared `localStorage` JWT; `AppShell` redirected during render; status badge lacked `Connecting` / `Temporarily unavailable` / `Database unavailable` states and retry control. | Poor UX and avoidable sign-outs during brief API restarts. | Hardened `auth.tsx`, `api.ts`, and `AppShell.tsx` with explicit statuses, retry button, and automatic recovery checks. |
| RC-9 | No structured backend request logging | FastAPI middleware set `X-Correlation-Id` and security headers but emitted no structured JSON access/error logs. | Harder to diagnose failed requests in production. | Added structured JSON request logger (never logging passwords, cookies, Authorization headers, or API keys). |
| RC-10 | Missing `dataset` secure download (presigned URL) & delete endpoints | Datasets could be uploaded and confirmed, but lacked presigned download and cross-org-protected delete endpoints. | Incomplete file lifecycle for private S3/local storage. | Added `GET /v1/datasets/{dataset_id}/download` and `DELETE /v1/datasets/{dataset_id}` with RBAC and tenant scoping. |
