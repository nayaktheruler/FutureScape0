# Futurescape — Deployment Runbook

## 1. Environments
- **Local Development:** SQLite WAL + local private storage + inline/thread dev worker fallback (no Docker required).
- **Shared Dev / Staging / Production:** Docker Compose / container orchestrator with PostgreSQL 16, Redis 7, MinIO/S3, FastAPI API, isolated `worker` container (`worker_internal` network with no outbound internet), and Next.js Web app.

## 2. Local Quickstart (Windows PowerShell)

### Start API Server (Port 8000)
```powershell
cd d:\Futurescape\apps\api
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Start Web App (Port 3000)
```powershell
cd d:\Futurescape\apps\web
npm run dev
```

### Optional Standalone Worker
```powershell
cd d:\Futurescape\apps\worker
..\api\.venv\Scripts\python.exe worker.py
```

### Demo Credentials (Isolated Synthetic Tenant Only)
- Email: `demo@futurescape.local`
- Password: `DemoPass123!`
- (Or click **Explore Synthetic Demo** on the landing page.)

## 3. Docker Compose Deployment (Staging / Production Base)
```bash
cp .env.example .env
# Edit .env with strong random JWT_SECRET_KEY, POSTGRES_PASSWORD, MINIO_ROOT_PASSWORD
docker compose -f infra/docker-compose.yml up -d --build
```

## 4. Production Release Checklist
1. CI lint, typecheck, pytest, and Next.js build green.
2. Run database migrations (`alembic upgrade head`).
3. Verify `/health` returns `200 ok`.
4. Confirm `APP_ENV=production` disables dev-only verification/reset token echoes.
5. Verify CORS allowlist matches production domain only.
6. Confirm worker container has CPU/memory limits and no outbound internet route.
