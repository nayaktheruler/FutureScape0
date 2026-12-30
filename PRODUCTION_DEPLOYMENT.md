# Futurescape — Docker-Free Production Deployment Guide (Vercel + Native Cloud)

Futurescape runs **100% without Docker or Docker Compose**, locally and in production.

---

## 1. Recommended Production Architecture (No Docker)

| Layer | Recommended Host | Root / Entrypoint | Notes |
| --- | --- | --- | --- |
| **Frontend (`apps/web`)** | **Vercel** (`Next.js 15.5`) | Root Directory: `apps/web` | Native Vercel build (`apps/web/vercel.json`) |
| **Backend API (`apps/api`)** | **Render / Railway / Fly.io / VM** (native Python 3.11) | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 2` | Full NumPy/Pandas/SciPy/scikit-learn/ReportLab stack exceeds Vercel's 250 MB Python serverless limit |
| **Background Worker (`apps/worker`)** | Managed Background Worker service (same host) | `python apps/worker/worker.py` | Consumes Redis queue or polls DB for `QUEUED` jobs; keeps API responsive |
| **Database** | Managed **PostgreSQL 16** (Neon / Supabase / Render PG / RDS) | `DATABASE_URL=postgresql+psycopg://...` | Run `alembic upgrade head` on release |
| **Queue & Cache** | Managed **Redis 7** (Upstash / Redis Cloud / Render Key Value) | `REDIS_URL=rediss://...` | Optional in small deployments (`RUN_SYNC_DEV_FALLBACK=false` when worker runs) |
| **Private File Storage** | **AWS S3** (private bucket, AES-256, presigned GET URLs) | `STORAGE_BACKEND=s3` | Never expose AWS keys to Vercel/browser |
| **Authentication** | **Firebase Auth** (`futurescape-74116`) + Backend JWT | `NEXT_PUBLIC_FIREBASE_*` + `FIREBASE_PROJECT_ID` | Add your Vercel production domain to Firebase Authorized Domains |

> **Why not run the full FastAPI backend on Vercel Serverless?**
> A minimal ASGI entry point is provided at `apps/api/api/index.py` for reference/lightweight forks, **but** Vercel Python serverless functions enforce a 250 MB unzipped bundle limit and an ephemeral filesystem with no persistent background workers. Because FutureScape uses `numpy`, `pandas`, `scipy`, `scikit-learn`, `reportlab`, `openpyxl`, `firebase-admin`, and `boto3`, deploying `apps/api` on a native Python service (Render/Railway/VM) preserves 100% of simulation, ML, and PDF features with zero degradation.

---

## 2. Vercel Frontend Deployment (`apps/web`)

1. Import GitHub repository `https://github.com/nayaktheruler/FutureScape0` into Vercel.
2. Set **Root Directory** to `apps/web` *(required to prevent `[NEXT_NO_VERSION]`, since root `package.json` is the monorepo task runner and `next` lives in `apps/web/package.json`)*.
3. Framework Preset: **Next.js** • Node.js Version: **22.x** • Build Command: `npm run build` • Install Command: `npm install` • Output Directory: *Next.js default* (automatically reads `apps/web/vercel.json`; do **not** add a conflicting root `vercel.json`).
4. Add **public-only** environment variables in Vercel Project Settings:
   - `NEXT_PUBLIC_API_BASE_URL` = `https://<your-fastapi-api-domain>`
   - `NEXT_PUBLIC_FIREBASE_API_KEY`
   - `NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN`
   - `NEXT_PUBLIC_FIREBASE_PROJECT_ID`
   - `NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET`
   - `NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID`
   - `NEXT_PUBLIC_FIREBASE_APP_ID`
   - `NEXT_PUBLIC_FIREBASE_MEASUREMENT_ID`
5. Never put `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `STRIPE_SECRET_KEY`, `AWS_SECRET_ACCESS_KEY`, `DATABASE_URL`, or `JWT_SECRET_KEY` in Vercel frontend env vars!
6. Deploy from branch **`main`**.

---

## 3. Native Backend API Deployment (Render / Railway / VM — Zero Docker)

**Build Command:**
```bash
pip install -r apps/api/requirements.txt
```

**Release / Migration Command:**
```bash
cd apps/api && alembic upgrade head
```

**Start Command (API):**
```bash
cd apps/api && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2
```

**Start Command (Background Worker — separate service):**
```bash
python apps/worker/worker.py
```

**Backend Environment Variables (Placeholders Only):**
```bash
APP_ENV=production
CORS_ORIGINS=https://<your-vercel-app>.vercel.app
CORS_ORIGIN_REGEX=https://.*\.vercel\.app
JWT_SECRET_KEY=<64+ char random secret>
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60

DATABASE_URL=postgresql+psycopg://<USER>:<PASSWORD>@<HOST>:5432/<DB>
REDIS_URL=rediss://<USER>:<PASSWORD>@<HOST>:6379/0
RUN_SYNC_DEV_FALLBACK=false

STORAGE_BACKEND=s3
AWS_REGION=<REGION>
AWS_S3_BUCKET=<PRIVATE_BUCKET>
AWS_ACCESS_KEY_ID=<IAM_KEY>
AWS_SECRET_ACCESS_KEY=<IAM_SECRET>
AWS_S3_PRESIGN_EXPIRE_SECONDS=900

FIREBASE_PROJECT_ID=futurescape-74116
FIREBASE_CREDENTIALS_PATH=<optional path to service account JSON>

GEMINI_API_KEY=<OPTIONAL>
ANTHROPIC_API_KEY=<OPTIONAL>
OPENAI_API_KEY=<OPTIONAL>
STRIPE_SECRET_KEY=<OPTIONAL_sk_live>
STRIPE_WEBHOOK_SECRET=<OPTIONAL_whsec>

MARKET_DATA_PROVIDER=auto
TWELVEDATA_API_KEY=<OPTIONAL_LICENSED>
ALPHAVANTAGE_API_KEY=<OPTIONAL_LICENSED>
TRUEDATA_API_KEY=<OPTIONAL_LICENSED>
```

---

## 4. Background Worker Strategy (`apps/worker/worker.py`)
- **Recommended:** Dedicated managed Python background worker running `python apps/worker/worker.py` (supports both Redis `BLPOP` queue and PostgreSQL `QUEUED` polling fallback).
- **Alternative (low traffic):** Set `RUN_SYNC_DEV_FALLBACK=true` only on small staging instances (not recommended for >5k Monte Carlo iterations or concurrent ML training).
- **Note on Vercel Cron Jobs:** Vercel Cron can hit authenticated HTTPS endpoints on a schedule (e.g., risk alert evaluation or market snapshot refresh), but cannot replace long-running ML training or high-iteration Monte Carlo workers due to function execution timeouts.

---

## 5. Firebase Console Checklist
1. Open **Firebase Console → `futurescape-74116` → Authentication → Settings → Authorized domains**.
2. Add your deployed **Vercel domain** (e.g., `futurescape0.vercel.app`).
3. Enable **Phone** under `Authentication → Sign-in method` for live SMS OTP.
4. For production real SMS delivery, enable Blaze billing and configure SMS region allowlist.

---

## 6. Local Development (No Docker Required)
```powershell
npm install
npm run dev
```
Runs FastAPI (`http://127.0.0.1:8000`) + Next.js (`http://localhost:3000` or `3001`) + SQLite WAL (`data/futurescape.db`) natively with zero Docker.
