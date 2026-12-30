# Futurescape — Production Deployment Guide

> **Notice:** Do **not** deploy to production without explicit owner sign-off and completion of the pre-launch checklist below.

---

## 1. Recommended Production Topology
- **Edge / TLS Proxy:** Nginx, Caddy, or cloud ALB terminating HTTPS (TLS 1.2+), adding CSP header, forwarding `X-Forwarded-For` and `X-Forwarded-Proto`.
- **Frontend:** Next.js `15.5` production server (`npm --prefix apps/web run build && npm --prefix apps/web run start`) behind CDN/edge.
- **Backend API:** FastAPI via Uvicorn/Gunicorn (`--workers 2–4`, **no** `--reload`), `APP_ENV=production`.
- **Worker:** Dedicated `apps/worker/worker.py` container (`RUN_SYNC_DEV_FALLBACK=false`, `read_only: true`, CPU/RAM limits in `infra/docker-compose.yml`).
- **Database:** Managed PostgreSQL 16 (`DATABASE_URL=postgresql+psycopg://...`). Do not run multi-replica SQLite in production.
- **Queue / Cache:** Redis 7 (`REDIS_URL=redis://...`) with AOF persistence.
- **Object Storage:** Private AWS S3 bucket (`STORAGE_BACKEND=s3`, block all public access, AES-256 encryption, presigned GET URLs).

---

## 2. Production Environment Variables Checklist (Placeholders Only)
Generate fresh production secrets — never reuse development credentials:

```bash
APP_ENV=production
CORS_ORIGINS=https://app.yourdomain.com
JWT_SECRET_KEY=<64+ char random secret via secrets.token_urlsafe(48)>
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60

DATABASE_URL=postgresql+psycopg://futurescape:<STRONG_PASSWORD>@<DB_HOST>:5432/futurescape
REDIS_URL=redis://<REDIS_HOST>:6379/0
RUN_SYNC_DEV_FALLBACK=false

STORAGE_BACKEND=s3
AWS_REGION=<REGION>
AWS_S3_BUCKET=<PRIVATE_BUCKET_NAME>
AWS_ACCESS_KEY_ID=<IAM_KEY>
AWS_SECRET_ACCESS_KEY=<IAM_SECRET>
AWS_S3_PRESIGN_EXPIRE_SECONDS=900

FIREBASE_PROJECT_ID=futurescape-74116
FIREBASE_CREDENTIALS_PATH=/run/secrets/firebase-service-account.json

# AI Copilot (optional — backend only)
GEMINI_API_KEY=<OPTIONAL>
ANTHROPIC_API_KEY=<OPTIONAL>
OPENAI_API_KEY=<OPTIONAL>

# Billing (required before live payments)
STRIPE_SECRET_KEY=<sk_live_...>
STRIPE_WEBHOOK_SECRET=<whsec_...>

# Market Data (commercial license required!)
MARKET_DATA_PROVIDER=auto
TWELVEDATA_API_KEY=<LICENSED_KEY>
ALPHAVANTAGE_API_KEY=<LICENSED_KEY>
TRUEDATA_API_KEY=<LICENSED_KEY>

# Frontend (public only — NEVER place server secrets here)
NEXT_PUBLIC_API_BASE_URL=https://api.yourdomain.com
NEXT_PUBLIC_FIREBASE_API_KEY=<PUBLIC_KEY>
NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN=futurescape-74116.firebaseapp.com
NEXT_PUBLIC_FIREBASE_PROJECT_ID=futurescape-74116
NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET=futurescape-74116.firebasestorage.app
NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID=577435254253
NEXT_PUBLIC_FIREBASE_APP_ID=<PUBLIC_APP_ID>
```

---

## 3. Pre-Launch Security & Config Checklist
- [ ] Replace all dev API keys, JWT secrets, and DB passwords; rotate any secret ever pasted in chat/logs.
- [ ] Set `APP_ENV=production` (enables `Strict-Transport-Security`, disables dev verification/reset token fields, triggers startup warnings if JWT secret is weak or CORS is `*`).
- [ ] Configure **Firebase Console (`futurescape-74116`)**:
  - Enable **Phone** sign-in provider under `Authentication → Sign-in method`.
  - Add production domain under `Authentication → Settings → Authorized domains` (keep `localhost` for dev only or use a separate staging Firebase project).
  - Configure billing (Blaze plan) & SMS region policy for real OTP delivery.
  - Mount Firebase Admin service-account JSON for `check_revoked=True`.
- [ ] Gate `POST /v1/billing/plan` behind verified Stripe Checkout & webhook signature verification (`STRIPE_WEBHOOK_SECRET`).
- [ ] Clean up any legacy test/demo rows or disable `/v1/auth/demo-session` if unwanted on public production.
- [ ] Configure reverse-proxy HTTPS redirect + CSP header allowing Firebase Auth & reCAPTCHA origins.
- [ ] Set up automated daily PostgreSQL backups (`pg_dump`) + S3 versioning + tested restore drill.
- [ ] Plan `next` 15 → 16 upgrade to resolve transitive `postcss` build-time advisory.

---

## 4. Docker Compose Deployment Commands
```bash
# 1. Validate compose file
docker compose -f infra/docker-compose.yml config

# 2. Build & start stack
docker compose -f infra/docker-compose.yml up -d --build

# 3. Run Alembic database migrations inside API container
docker compose -f infra/docker-compose.yml exec api alembic upgrade head

# 4. Verify live health
curl -f https://api.yourdomain.com/api/health
```

---

## 5. Graceful Shutdown & Rollback
- **Graceful shutdown:** FastAPI `lifespan` disposes the SQLAlchemy engine cleanly on `SIGTERM` (`engine.dispose()`), emitting structured JSON `{"event": "shutdown", "status": "clean"}`.
- **Rollback:** Keep previous Docker image tag; roll back container image first. Only run `alembic downgrade` if a migration is reversible and verified against a backup.
