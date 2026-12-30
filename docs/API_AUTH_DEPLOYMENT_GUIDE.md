# Futurescape — API, Auth, S3 & Deployment Guide

## 1. Local Development Commands (Windows PowerShell)

### Backend API (`http://127.0.0.1:8000`)
```powershell
cd d:\Futurescape\apps\api
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Database Migrations (Alembic)
```powershell
cd d:\Futurescape\apps\api
.\.venv\Scripts\alembic.exe upgrade head
```

### Frontend Web App (`http://localhost:3000` or `http://localhost:3001`)
```powershell
cd d:\Futurescape\apps\web
npm run dev
```
> Note: If another project occupies port `3000`, Next.js starts on `http://localhost:3001`. Both ports `3000` and `3001` are allowlisted in `CORS_ORIGINS`.

### Health Endpoints
- `GET http://127.0.0.1:8000/health`
- `GET http://127.0.0.1:8000/api/health` — live Backend, Database, Redis, S3, and Version status
- `POST http://127.0.0.1:8000/v1/health/connections/test` — authenticated Owner/Admin active probe (DB read/write, Storage, S3, Redis, Firebase, Stripe, Gemini, Anthropic, OpenAI)

## 2. Docker Compose Startup (PostgreSQL + Redis + MinIO + Isolated Worker)
```bash
cp .env.example .env
# Populate JWT_SECRET_KEY, POSTGRES_PASSWORD, MINIO_ROOT_PASSWORD, and provider keys
docker compose -f infra/docker-compose.yml up -d --build
```
Network topology:
- `postgres`, `redis`, `minio`, `api`, and `worker` communicate over the internal `worker_internal` network (no outbound internet for `worker`).
- `api` and `web` communicate on `default`.
- `postgres`, `redis`, and `minio` ports bind only to `127.0.0.1` on the host.
- `api` exposes a real health check on `/api/health`; `web` waits until `api` is healthy.

## 3. Environment Variables Required

| Variable | File | Purpose |
|---|---|---|
| `APP_ENV`, `CORS_ORIGINS`, `JWT_SECRET_KEY`, `JWT_EXPIRE_MINUTES` | `.env` | Server env, strict CORS allowlist, HS256 JWT signing |
| `DATABASE_URL` | `.env` | SQLite locally or `postgresql+psycopg://...` in Docker/prod |
| `REDIS_URL`, `RUN_SYNC_DEV_FALLBACK` | `.env` | Optional Redis job queue; inline fallback in local dev |
| `STORAGE_BACKEND`, `LOCAL_STORAGE_PATH` | `.env` | `local` (default) or `s3` |
| `AWS_REGION`, `AWS_S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_PRESIGN_EXPIRE_SECONDS` | `.env` | Private AWS S3 bucket config via `boto3` (SSE-AES256 + presigned GET URLs) |
| `STRIPE_SECRET_KEY` | `.env` | Stripe Secret API key (`sk_test_...` / `sk_live_...`) |
| `STRIPE_WEBHOOK_SECRET` | `.env` | Stripe **webhook signing secret** (`whsec_...`) — distinct from `STRIPE_SECRET_KEY` |
| `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `COPILOT_PROVIDER` | `.env` | Backend-only AI provider keys |
| `FIREBASE_PROJECT_ID`, `FIREBASE_CREDENTIALS_PATH` | `.env` | Optional Firebase Admin ID token verification |
| `NEXT_PUBLIC_API_BASE_URL` | `apps/web/.env.local` | Public backend API base URL (never put secrets here) |

## 4. Remaining External Configuration Requirements
1. **AWS S3:** Supply `AWS_S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, and set `STORAGE_BACKEND=s3` to activate live AWS S3 bucket uploads/downloads and presigned URLs. Keep **Block Public Access ON**.
2. **Stripe Webhooks:** Supply a real `whsec_...` signing secret for `STRIPE_WEBHOOK_SECRET` (separate from `STRIPE_SECRET_KEY`).
3. **PostgreSQL & Redis (Prod/Docker):** Install Docker Desktop or provision managed PostgreSQL 16 and Redis 7.
4. **Firebase Auth (Optional):** Supply Firebase project ID + service account JSON path if switching from local `scrypt` + JWT auth.
5. **Security:** Rotate any API keys shared in chat before deploying to production, terminate TLS 1.2+ at ingress, and store secrets in a managed secret manager.
