# Futurescape — Complete Project Audit

**Audit Date:** 2026-12-26  
**Audited Revision:** Working tree (`d:\Futurescape`, local workspace)  
**Scope:** Full-stack monorepo (`apps/api`, `apps/web`, `apps/worker`, `scripts`, `infra`, `data`)

---

## 1. Architecture Summary

| Layer | Technology | Entrypoint / Location | Status |
| --- | --- | --- | --- |
| Frontend | Next.js `15.5.31`, React `19`, TypeScript, Tailwind CSS `v4`, Recharts, `@xyflow/react`, Firebase Web SDK `13.5.1` | `apps/web` (27 routes compiled) | Healthy |
| Backend API | FastAPI `0.168.4`, SQLAlchemy `2.0`, Alembic `1.14+`, Pydantic v2, Uvicorn | `apps/api/app/main.py` (9 v1 routers) | Healthy |
| Simulation & ML | NumPy `2.1.3`, Pandas `2.2.3`, SciPy `1.15.3`, scikit-learn `1.9.1`, safe AST parser, ReportLab | `apps/api/app/engine/*` | Healthy |
| Database (Dev) | SQLite WAL (`data/futurescape.db`, 50 tables, 152 indexes, Alembic `0003_viability_and_stocks`) | `apps/api/app/core/database.py` | Healthy (60 legacy orphan FK rows documented) |
| Database (Prod Target) | PostgreSQL 16 (`infra/docker-compose.yml`, `psycopg[binary]`) | Configured via `DATABASE_URL` | Ready in Compose; not running locally |
| Background Worker | Standalone Python worker (Redis queue or DB-poll fallback) | `apps/worker/worker.py` | Present; optional in dev |
| Storage | Private AWS S3 (`boto3`, AES256 + presigned URLs) with local private filesystem fallback | `apps/api/app/core/storage.py` | Local active; S3 awaiting credentials |
| Orchestration | One-command launcher (`npm run dev`, `health`, `migrate`, `test`, `backup:db`, `audit:sys`) | `scripts/dev.mjs`, `package.json` | Verified |

---

## 2. Inventory of Modules & Endpoints

### Backend API Routers (`apps/api/app/api/v1/`)
1. `auth.py` — Signup, Login (`scrypt` + HS256 JWT + `jti` revocation), Demo session, Firebase ID token verification (`/v1/auth/firebase`), Logout, `/me`, TOTP MFA setup/enable, Email verify, Password reset, Account disable.
2. `orgs.py` — Roles, Organization CRUD, Member listing/role updates, Invitations & accept.
3. `projects.py` — Project CRUD (template bootstrap), Comments, Approvals, Actuals calibration.
4. `data_models.py` — CSV/XLSX dataset upload/profile/confirm/download/delete, Model templates, Model variables/edges, Validation, Assumption approval/version branching.
5. `simulations.py` — Scenario CRUD, Idempotent simulation run creation, Run list/detail/cancel/results/explanations, Project comparison, CSV/PDF report exports.
6. `governance.py` — Live Overview KPIs, Audit events & CSV export, Billing & quotas, Scoped API keys, SSRF-protected Webhooks, Integrations, Notifications, Feedback, Detailed/Connection health checks, **new** `GET /v1/health/metrics`.
7. `startup.py` — Business profile, Survival Monte Carlo, Hiring impact, What-If grid, Digital Twin & snapshots, Risk early warnings, Decision memory & regret, Cited competitors, TAM/SAM/SOM markets, Action planner, Tool-grounded AI Co-Founder.
8. `viability.py` — Business viability analyses, Document extraction (`pdf`/`csv`/`xlsx`) with injection flags, Cited research sources, PDF export, Real `scikit-learn` ML training registry.
9. `stocks.py` — Provider status, NSE/BSE directory search, Market overview, Quotes, Technicals, Grounded research assistant, Watchlists, Alerts.

### Frontend Routes (`apps/web/src/app/`)
All 27 Next.js routes build cleanly: `/`, `/_not-found`, `/login`, `/signup`, `/onboarding`, `/overview`, `/cofounder`, `/viability`, `/stocks`, `/survival`, `/digital-twin`, `/intelligence`, `/projects`, `/projects/new`, `/projects/[id]`, `/studio`, `/comparison`, `/scenarios`, `/data-sources`, `/models`, `/reports`, `/integrations`, `/team`, `/audit`, `/billing`, `/settings`.

---

## 3. Environment Variable Audit (Keys Only — Zero Values Exposed)

### Root `.env`
- **Configured (`SET`):** `APP_ENV`, `APP_NAME`, `API_PORT`, `WEB_PORT`, `CORS_ORIGINS`, `JWT_SECRET_KEY` (64 chars), `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`, `FIREBASE_PROJECT_ID`, `DATABASE_URL`, `RUN_SYNC_DEV_FALLBACK`, `STORAGE_BACKEND`, `LOCAL_STORAGE_PATH`, `S3_BUCKET`, `MAX_UPLOAD_MB`, `MAX_UPLOAD_ROWS`, `MAX_UPLOAD_COLS`, `MAX_MONTE_CARLO_ITERATIONS`, `SIMULATION_TIMEOUT_SECONDS`, `PROVIDER_TEST_TIMEOUT_SECONDS`, `COPILOT_PROVIDER`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `STRIPE_SECRET_KEY`, `AWS_REGION`, `AWS_S3_PRESIGN_EXPIRE_SECONDS`.
- **Empty / Optional (`EMPTY`):** `FIREBASE_CREDENTIALS_PATH`, `REDIS_URL`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `AWS_S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`.
- **Missing vs `.env.example`:** `STRIPE_WEBHOOK_SECRET`, `MARKET_DATA_PROVIDER`, `TWELVEDATA_API_KEY`, `ALPHAVANTAGE_API_KEY`, `TRUEDATA_API_KEY`, `MARKET_CACHE_TTL_SECONDS`.

### Frontend `apps/web/.env.local`
- All 8 public keys are `SET`: `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_FIREBASE_API_KEY`, `NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN`, `NEXT_PUBLIC_FIREBASE_PROJECT_ID`, `NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET`, `NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID`, `NEXT_PUBLIC_FIREBASE_APP_ID`, `NEXT_PUBLIC_FIREBASE_MEASUREMENT_ID`.
- Zero server secrets present in `apps/web`.

---

## 4. Dependency Check Summary
- **Python (`apps/api/.venv`):** `pip check` reports **No broken requirements found.** Outdated packages: `11` minor/major upgrades available (including `fastapi 0.168.4 -> 0.168.5`, `httpx 0.28.1 -> 0.29.0`, `numpy 2.1.3 -> 2.4.6`, `pandas 2.2.3 -> 3.1.2`, `pytest 8.4.2 -> 9.2.0`, `redis 5.3.1 -> 8.2.1`, `reportlab 4.5.1 -> 5.2.0`, `scipy 1.15.3 -> 1.17.1`). Pinned deliberately in `requirements.txt` for ABI compatibility.
- **Node (`apps/web`):** `npm audit` reports **0 critical, 1 high (`postcss <=8.5.17` transitive via `next@15.5.31`), 1 moderate (`next`)**. Remediation requires major upgrade to `next@16.5.3` (deferred to avoid breaking React 19/Next 15 app routes without dedicated migration testing).

---

## 5. Bugs, Technical Debt & Fixes Applied During This Audit
1. **Firebase Phone OTP client lifecycle & MFA (`apps/web/src/lib/firebase.ts`, `login/page.tsx`, `settings/page.tsx`):** Fixed reCAPTCHA one-time-use cleanup/render, added E.164 normalization, Resend cooldown, Change Phone Number, expired confirmation clearing, full error mapping, and Phone MFA challenge/enrollment flows.
2. **Backend Firebase token verification (`apps/api/app/api/v1/auth.py`):** Added rate limiting, explicit `aud`/`iss` validation, `409 ACCOUNT_LINK_CONFLICT` protection, `IntegrityError` handling, `phone_number` field, and audit logging.
3. **Unvalidated ML/document uploads (`apps/api/app/api/v1/viability.py`):** Added `validate_upload_file` (size, magic bytes, macro/zip-bomb & binary NUL rejection) and rate limiting on `/ml/train` and `/analyses/{id}/upload-doc`.
4. **URL scheme XSS hardening (`apps/api/app/core/security.py`, `startup.py`, `viability.py`):** Added `validate_http_url()` rejecting `javascript:`, `data:`, and `vbscript:` schemes on competitor and research source URLs.
5. **Download header injection fix (`apps/api/app/api/v1/data_models.py`):** Added `sanitize_download_filename()` on `Content-Disposition`.
6. **API key scope validation (`apps/api/app/api/v1/governance.py`):** Validated `scopes` strictly against `ALL_PERMISSIONS`.
7. **Storage key ownership defense-in-depth (`apps/api/app/api/v1/simulations.py`):** Added `verify_key_belongs_to_org()` before reading run artifact bytes.
8. **Rate limiter unbounded memory leak (`apps/api/app/core/rate_limit.py`):** Added automatic stale bucket pruning.
9. **N+1 query fix (`apps/api/app/api/v1/projects.py`):** Replaced `4 × N` count queries in `list_projects` with 4 batched `GROUP BY` queries.
10. **Runtime monitoring & graceful shutdown (`apps/api/app/core/metrics.py`, `main.py`, `governance.py`, `settings/page.tsx`):** Added request/latency/error telemetry, `GET /v1/health/metrics`, production startup guards, HSTS in prod, `engine.dispose()` on shutdown, and live telemetry readout in Settings.
11. **Stock endpoints rate limiting (`apps/api/app/api/v1/stocks.py`):** Added rate limits to search, technicals, and assistant endpoints.
12. **Atomic backup & maintenance tooling (`scripts/backup_db.py`, `scripts/audit_system.py`, `scripts/perf_bench.py`, `package.json`):** Added automated SQLite WAL online backup/verify/restore, repeatable audit checks, and real perf benchmark scripts.

---

## 6. Code Quality & Non-Functional Feature Check
- Frontend scan: **0 `dangerouslySetInnerHTML`, 0 `eval()`, 0 `new Function()`, 0 `console.log`, 0 `TODO`/`FIXME`**.
- Dynamic `href={...}` attributes: **all internal Next.js routes** (no untrusted external links).
- Integrations page: planned third-party connectors (`Google Sheets`, `QuickBooks / Xero`, `Stripe Revenue`, `HubSpot CRM`, `PostgreSQL / Warehouse`) are honestly labeled **`Planned`** — no fake connected buttons.
- Stock Market Intelligence: when no commercial provider key is configured, honestly returns `provider_not_configured` with zero fabricated prices.
