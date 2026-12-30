# Futurescape

> **Simulate the consequences. Decide with confidence.**

Futurescape is an **AI-assisted, explainable business decision simulation & startup intelligence platform**. Instead of asking a chatbot to guess future numbers, Futurescape runs real mathematical simulation engines (deterministic unit economics, seeded Monte Carlo uncertainty, sensitivity tornado, parameter sweeps, survival/runway, hiring impact, what-if grids, and forecast-vs-actual calibration) while tool-grounded AI assistants explain results with provenance.

---

## Core Capabilities

- **Decision Control Room (`/studio`)** — Interactive React Flow dependency graph, editable variable/formula inspector with safe AST validation, assumption approval workflow, and simulation run console.
- **Future Comparison (`/comparison`)** — Baseline vs optimistic / downside / stress-test scenario cards, KPI deltas, monthly time-series, P10/P50/P90 uncertainty bands, sensitivity tornado, price sweep curve, engine attribution, and PDF/CSV exports.
- **Startup Intelligence (`/cofounder`, `/survival`, `/digital-twin`, `/intelligence`)** — Tool-grounded AI Co-Founder, Startup Survival & Runway Monte Carlo, Hiring Impact Simulator, What-If Grid (125 scenarios), 3D Business Digital Twin with snapshots, Risk Early Warnings, Decision Memory & Regret Analyzer, Cited Competitor Tracking, TAM/SAM/SOM Market Estimator, and Human-Approved Action Planner.
- **AI Business Viability & ML Registry (`/viability`)** — Business viability scoring (`PROMISING`, `PROMISING WITH RISKS`, `HIGH RISK`, `INSUFFICIENT EVIDENCE`), PDF/CSV/XLSX document extraction with injection detection, cited research sources, downloadable PDF report, and real `scikit-learn` training/evaluation registry (with explicit consent & baseline comparisons).
- **Dynamic Stock Market Intelligence (`/stocks`)** — Indian NSE/BSE directory, real provider adapter architecture (`Twelve Data`, `Alpha Vantage`, `TrueData`; commercial license required — NSE MCP intentionally excluded), technical indicators (SMA/EMA/RSI/MACD/Bollinger/Volatility), grounded research assistant, watchlists, and alerts. Returns `provider_not_configured` honestly when no API key is set (zero fake prices).
- **Authentication & Multi-Tenant Security** — Local `scrypt` + HS256 JWT (`jti` revocation, TOTP MFA) **and** Firebase Authentication (Email/Password, Google Sign-In, Phone OTP with reCAPTCHA + Phone MFA enrollment/resolution), verified cryptographically on `/v1/auth/firebase`. 6 RBAC roles, strict organization isolation, audit logs, API keys, SSRF-protected webhooks, usage quotas, and rate limiting.
- **Observability & Maintenance** — Live `/api/health`, `/v1/health/connections`, and authenticated `/v1/health/metrics` runtime telemetry panel inside **Settings**, atomic SQLite WAL online backup/verify/restore script, and repeatable security/DB audit script.

---

## Quickstart — One Command (Local Development)

From the project root (`d:\Futurescape`):
```powershell
npm install
npm run dev
```

`npm run dev` runs preflight checks, verifies `.env` and live DB connectivity, starts FastAPI on `http://127.0.0.1:8000`, starts Next.js on `http://localhost:3000` (auto-falling back to `3001` if `3000` is occupied), avoids duplicate processes, and displays a startup status dashboard.

### Root Commands
| Command | Purpose |
| --- | --- |
| `npm run dev` | Start API + Web (+ worker if `REDIS_URL` set) |
| `npm run dev:worker` | Start API + Web + standalone simulation worker |
| `npm run health` | Run preflight, DB, and live service checks |
| `npm run migrate` | Run `alembic upgrade head` |
| `npm test` | Run backend `pytest -v` suite (`26` tests) |
| `npm run build` | Build Next.js production bundle (`27` routes; isolated `.next/`) |
| `npm --prefix apps/web run typecheck` | Run TypeScript `tsc --noEmit` |
| `npm run backup:db` | Create atomic online SQLite backup + SHA-256 checksum |
| `npm run audit:sys` | Run DB integrity, FK, duplicate, secret scan & pip outdated check |

### Environment Setup
1. Copy `.env.example` → `.env` and configure secrets (`JWT_SECRET_KEY`, `DATABASE_URL`, optional AI/Stripe/S3/market-data keys, `FIREBASE_PROJECT_ID`).
2. Create `apps/web/.env.local` with `NEXT_PUBLIC_API_BASE_URL` and public `NEXT_PUBLIC_FIREBASE_*` keys (never place server secrets in `apps/web/.env.local`).
3. For Firebase Phone OTP, enable **Phone** under Firebase Console → `Authentication → Sign-in method`.

### Synthetic Demo Workspace
- Email: `demo@futurescape.local` (or click **Launch Synthetic Demo Workspace** on `/login`).

---

## Project Structure
```text
d:\Futurescape
├── apps/
│   ├── api/            # FastAPI backend, SQLAlchemy models, Alembic migrations, engines, pytest suite
│   ├── web/            # Next.js 15 App Router frontend (27 routes), Cosmic Dark & Aura Light UI
│   └── worker/         # Isolated simulation worker (Redis queue or DB polling fallback)
├── infra/              # Production-like docker-compose.yml (Postgres, Redis, MinIO, API, worker, web)
├── packages/contracts/ # Shared API/domain contracts
├── scripts/            # dev.mjs, backup_db.py, audit_system.py, perf_bench.py
├── docs/               # Architecture, ADRs, threat model, runbooks
├── .env.example        # Safe placeholder environment template
└── .github/workflows/  # CI workflow (pytest, pip check, next build)
```

---

## Audit, Operations & Security Documentation
- [Project Audit](PROJECT_AUDIT.md)
- [Test Report](TEST_REPORT.md)
- [Security Audit](SECURITY_AUDIT.md)
- [Performance Report](PERFORMANCE_REPORT.md)
- [Production Deployment Guide](PRODUCTION_DEPLOYMENT.md)
- [Maintenance Guide](MAINTENANCE_GUIDE.md)
- [Backup & Recovery Guide](BACKUP_AND_RECOVERY.md)
- [Known Issues & Blockers](KNOWN_ISSUES.md)
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md) · [Data Model](docs/DATA_MODEL.md) · [Security Threat Model](docs/SECURITY_THREAT_MODEL.md)
