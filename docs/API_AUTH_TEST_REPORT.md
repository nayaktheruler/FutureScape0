# Futurescape — API, Auth, S3 & Stripe Test Report

**Test Date:** 2026-12-24  
**Environment:** Windows local dev (`http://127.0.0.1:8000` API + `http://localhost:3001` Web + SQLite WAL `futurescape.db`)

## 1. Live Connectivity Check (`/v1/health/connections/test`)

| Service | Status | Latency | Notes |
|---|---|---|---|
| FastAPI Backend | **Connected** | `0 ms` | `/api/health` returned `status: ok`, `available: true` |
| Database (`sqlite`) | **Connected** | `16.0 ms` | Real `SELECT`, `INSERT`, verify, and `DELETE` passed |
| Object Storage (`local`) | **Connected** | `0 ms` | Private write, read, and delete verified |
| Stripe Billing API | **Connected** | `1109.0 ms` | Live `GET /v1/balance` HTTP `200` via `STRIPE_SECRET_KEY` |
| Google Gemini API | **Connected** | `1094.0 ms` | Live HTTP `200` (`50 models reachable`) |
| Anthropic Claude API | **Connected** | `969.0 ms` | Live HTTP `200` (`16 models reachable`) |
| OpenAI API | **Connected** | `1265.0 ms` | Live HTTP `200` (`95 models reachable`) |
| AWS S3 Private Bucket | **Disconnected** | — | Waiting for `AWS_S3_BUCKET` + IAM credentials (local private storage active) |
| Redis Queue & Cache | **Disconnected** | — | `REDIS_URL` not configured (local dev fallback active) |
| Firebase Auth | **Disconnected** | — | Not configured (local `scrypt` + JWT auth active) |

## 2. Automated & Live Test Results

- **Backend Pytest Suite:** `21 passed, 1 warning` (`5.04s`) — safe AST parser, accounting identities, seeded Monte Carlo reproducibility, correlated inputs, sensitivity, sweep, attribution, calibration, CSV formula injection, upload magic-byte checks, SSRF protection, RBAC, IDOR, prompt injection, logout token revocation, and demo tenant.
- **Live Auth & CORS Suite (Origin `http://localhost:3001`):** `9/9 passed` — preflight `OPTIONS`, signup (`201` + `scrypt$` hash in SQLite), duplicate (`409`), login (`200`), invalid password (`401`), session refresh (`/v1/auth/me` + `/v1/overview`), logout revocation (`401 TOKEN_REVOKED`), unauthenticated/forged JWT (`401`), cross-tenant denial (`403 TENANT_ACCESS_DENIED`).
- **Dataset / Storage Lifecycle:** Upload → `{org_id}/{project_id}/datasets/{uuid}.csv` key → Download (`200`) → Cross-org download & delete denied (`404`) → Owner delete removes file (`deleted_objects: 1`) → Path traversal guard raises `ValueError`.
- **Secret Leak Scan:** `0 leaks` across `apps/web/src`, `apps/api/app`, `docs`, and `.env.example`. Also verified zero raw keys appear in `/v1/health/connections/test` responses.
- **Frontend Production Build (`npm run build`):** `21/21` routes compiled cleanly with `.env.local` loaded.
- **Structured Logging:** Confirmed JSON request logs emitted without Authorization headers, cookies, passwords, or API keys.
- **Not Yet Run Locally:** Live AWS S3 bucket test (requires real `AWS_S3_BUCKET` + IAM credentials) and `docker compose up` (Docker is not installed on this Windows host).
