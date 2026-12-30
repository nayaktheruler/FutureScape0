<div align="center">

<!-- Animated-style Header Banner -->
<img src="https://capsule-render.vercel.app/api?type=waving&color=0:09071a,35:6d28d9,70:ec4899,100:06b6d4&height=210&section=header&text=FUTURESCAPE&fontSize=62&fontColor=ffffff&fontAlignY=38&desc=Simulate%20the%20consequences.%20Decide%20with%20confidence.&descAlignY=62&descSize=19" width="100%" alt="Futurescape Banner" />

<p align="center">
  <strong>AI-Assisted, Explainable Business Decision Simulation &amp; Startup Intelligence Platform</strong>
</p>

<!-- Colorful Status & Stack Badges -->
<p align="center">
  <a href="https://futurescape0.vercel.app">
    <img src="https://img.shields.io/badge/LIVE%20DEMO-futurescape0.vercel.app-00C853?style=for-the-badge&logo=vercel&logoColor=white" alt="Live Demo on Vercel" />
  </a>
  <a href="https://github.com/nayaktheruler/FutureScape0/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/nayaktheruler/FutureScape0/ci.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI%20Pipeline" alt="CI Status" />
  </a>
  <img src="https://img.shields.io/badge/Vercel-Ready%20(No%20Docker)-000000?style=for-the-badge&logo=vercel&logoColor=white" alt="Vercel Ready" />
  <img src="https://img.shields.io/badge/Next.js-15.5-000000?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js 15.5" />
  <img src="https://img.shields.io/badge/FastAPI-0.168-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11" />
  <img src="https://img.shields.io/badge/TypeScript-5.7-3178C6?style=for-the-badge&logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/Firebase-Auth%20%2B%20OTP-FFCA28?style=for-the-badge&logo=firebase&logoColor=black" alt="Firebase Auth" />
  <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/scikit--learn-ML%20Registry-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white" alt="scikit-learn" />
</p>

<p align="center">
  <a href="https://futurescape0.vercel.app"><b>🚀 Live App (Vercel)</b></a> •
  <a href="https://github.com/nayaktheruler/FutureScape0"><b>GitHub Repo</b></a> •
  <a href="PRODUCTION_DEPLOYMENT.md"><b>Deployment Guide</b></a> •
  <a href="SECURITY_AUDIT.md"><b>Security Audit</b></a> •
  <a href="TEST_REPORT.md"><b>Test Report</b></a> •
  <a href="PERFORMANCE_REPORT.md"><b>Benchmarks</b></a>
</p>

<p align="center">
  <a href="https://futurescape0.vercel.app">
    <img src="https://img.shields.io/badge/Production%20URL-https%3A%2F%2Ffuturescape0.vercel.app-7c3aed?style=flat-square&logo=googlechrome&logoColor=white" alt="Production URL" />
  </a>
</p>

</div>

---

## Why Futurescape?

> *"Before making an expensive business decision in the real world, test it in a simulated world."*

Instead of asking a chatbot to hallucinate future numbers, **Futurescape** runs **explicit, reproducible mathematical simulation engines** (deterministic unit economics, seeded `PCG64` Monte Carlo, sensitivity tornadoes, parameter sweeps, survival/runway, hiring impact, what-if grids, and forecast-vs-actual calibration) — while **tool-grounded AI copilots** explain results with full provenance and zero fabricated data.

---

## Core Modules

<table>
  <tr>
    <td width="50%">
      <h3>🎛️ Decision Control Room (<code>/studio</code>)</h3>
      Interactive React Flow dependency graph, editable variable/formula inspector with safe AST sandbox validation, assumption approvals, and immutable version branching.
    </td>
    <td width="50%">
      <h3>📊 Future Comparison (<code>/comparison</code>)</h3>
      Baseline vs optimistic / downside / stress-test cards, P10/P50/P90 uncertainty bands, distribution histograms, sensitivity tornado, sweep curves, and PDF/CSV exports.
    </td>
  </tr>
  <tr>
    <td width="50%">
      <h3>🚀 Startup Intelligence (<code>/survival</code>, <code>/cofounder</code>)</h3>
      Monte Carlo cash survival &amp; runway prediction, hiring impact simulator, 125-scenario What-If Grid, 3D Digital Twin with snapshots, risk early warnings, decision memory &amp; regret analysis, cited competitors, TAM/SAM/SOM, and human-approved action planner.
    </td>
    <td width="50%">
      <h3>🧠 AI Business Viability &amp; ML (<code>/viability</code>)</h3>
      Guided + document-based analysis (<code>PDF</code>/<code>CSV</code>/<code>XLSX</code>) with prompt-injection flags, cited sources, PDF reports, and genuine <code>scikit-learn</code> training &amp; evaluation registry.
    </td>
  </tr>
  <tr>
    <td width="50%">
      <h3>📈 Stock Intelligence (<code>/stocks</code>)</h3>
      Indian NSE/BSE directory, commercial provider adapter architecture (<code>Twelve Data</code>, <code>Alpha Vantage</code>, <code>TrueData</code>), technical indicators (SMA/EMA/RSI/MACD/Bollinger/Volatility), watchlists, and alerts. Zero fake prices.
    </td>
    <td width="50%">
      <h3>🔐 Enterprise Auth &amp; Security</h3>
      Firebase Auth (Email, Google Sign-In, Phone OTP with reCAPTCHA + Phone MFA) + local <code>scrypt</code>/JWT with revocation &amp; TOTP MFA, 6 RBAC roles, multi-tenant isolation, SSRF-protected webhooks, rate limiting, and audit logs.
    </td>
  </tr>
</table>

---

## Architecture (100% Docker-Free)

```mermaid
flowchart LR
    U["Browser / User"] --> V["Vercel (Next.js 15.5)\napps/web • 27 routes"]
    V -->|"HTTPS REST + Bearer JWT"| A["FastAPI Backend\napps/api • Native Python 3.11"]
    V -->|"Auth & Phone OTP"| F["Firebase Auth\nfuturescape-74116"]
    A -->|"Verify ID Token"| F
    A -->|"SQLAlchemy 2.0 + Alembic"| P["PostgreSQL 16 (Prod)\nSQLite WAL (Local Dev)"]
    A -->|"Presigned URLs (AES-256)"| S["AWS S3 Private Bucket"]
    A -->|"Job Queue / Cache"| R["Redis 7 (Managed)"]
    R --> W["Background Worker\napps/worker/worker.py"]
    W --> P
```

---

## Measured Verification & Benchmarks

| Check | Result |
| --- | --- |
| **Backend Automated Suite (`pytest`)** | `26 / 26 PASSED` (`9.01s`) |
| **TypeScript (`tsc --noEmit`)** | `0 errors` |
| **Next.js Production Build** | `27 / 27 routes compiled in 2.8s` |
| **Secret Hygiene Scan** | `0 hardcoded secrets` across `136` files |
| **GitHub Actions CI (`main`)** | `3 / 3 jobs GREEN` |
| **Monte Carlo (10,000 iter, warm NumPy)** | `35.90 ms` |
| **Startup Survival MC (1,000 iter, 18 mo)** | `4.85 ms` |
| **What-If Grid (125 combinations)** | `4.39 ms` |

---

## Quickstart — One Command (Local Dev, No Docker)

```powershell
# 1. Clone & install
git clone https://github.com/nayaktheruler/FutureScape0.git
cd FutureScape0
npm install

# 2. Configure environment (placeholders only in .env.example)
copy .env.example .env

# 3. Start API + Frontend (+ auto preflight, DB check, startup dashboard)
npm run dev
```

| Command | Description |
| --- | --- |
| `npm run dev` | Start FastAPI (`:8000`) + Next.js (`:3000` / `:3001`) |
| `npm run dev:worker` | Start API + Web + standalone simulation worker |
| `npm run health` | Verify `.env`, DB connectivity, and live endpoints |
| `npm run migrate` | Run `alembic upgrade head` |
| `npm test` | Run backend `pytest -v` suite |
| `npm run build` | Build Next.js production bundle |
| `npm --prefix apps/web run typecheck` | Run `tsc --noEmit` |
| `npm run backup:db` | Atomic online SQLite WAL backup + SHA-256 checksum |
| `npm run audit:sys` | DB integrity, FK check, secret scan & dependency report |

---

## Project Structure

```text
FutureScape0/
├── apps/
│   ├── api/                 # FastAPI backend, SQLAlchemy models, Alembic, engines, pytest
│   │   └── api/index.py     # Vercel Python ASGI entrypoint (lightweight reference)
│   ├── web/                 # Next.js 15.5 frontend (27 routes, Cosmic Dark & Aura Light)
│   │   └── vercel.json      # Vercel frontend deployment config
│   └── worker/              # Isolated simulation worker (Redis queue or DB poll)
├── packages/contracts/      # Shared RBAC/API contracts
├── scripts/                 # dev.mjs, backup_db.py, audit_system.py, perf_bench.py
├── docs/                    # Architecture, ADRs, threat model, runbooks
├── .github/workflows/ci.yml # Automated CI (syntax, pytest, typecheck, audit, build, secrets)
├── .env.example             # Safe placeholder environment variables
└── *.md                     # Production audit, security, performance & deployment reports
```

---

## Deployment & Operations Docs

- [Production Deployment Guide (Docker-Free)](PRODUCTION_DEPLOYMENT.md)
- [Project Audit](PROJECT_AUDIT.md) · [Test Report](TEST_REPORT.md) · [Security Audit](SECURITY_AUDIT.md) · [Performance Report](PERFORMANCE_REPORT.md)
- [Maintenance Guide](MAINTENANCE_GUIDE.md) · [Backup & Recovery](BACKUP_AND_RECOVERY.md) · [Known Issues](KNOWN_ISSUES.md)
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md) · [Data Model](docs/DATA_MODEL.md) · [Threat Model](docs/SECURITY_THREAT_MODEL.md)

<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:06b6d4,35:ec4899,70:6d28d9,100:09071a&height=110&section=footer" width="100%" alt="Footer Wave" />
  <p><sub>Built by <a href="https://github.com/nayaktheruler">nayaktheruler</a> • Simulate the consequences. Decide with confidence.</sub></p>
</div>
