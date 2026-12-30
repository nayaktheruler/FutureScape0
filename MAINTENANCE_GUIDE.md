# Futurescape — Maintenance Guide

## 1. Routine Operational Commands (From Project Root)

| Task | Command | Purpose |
| --- | --- | --- |
| Start full local stack | `npm run dev` | Preflight + API (`:8000`) + Web (`:3000`/`3001`) + optional worker |
| Health preflight check | `npm run health` | Verifies `.env`, DB connectivity, live API & web status |
| Run automated tests | `npm test` | Runs `pytest -v` in `apps/api/.venv` |
| Production web build | `npm run build` | Builds & type-checks all 27 Next.js routes |
| Run DB migrations | `npm run migrate` | Applies `alembic upgrade head` |
| Atomic DB backup | `npm run backup:db` | Runs `scripts/backup_db.py backup` (online WAL-safe + SHA-256) |
| Full system & secret audit | `npm run audit:sys` | Checks DB integrity, FK constraints, duplicates, secrets, outdated pip packages |
| Performance benchmark | `apps/api/.venv/Scripts/python.exe scripts/perf_bench.py` | Re-measures engine, API latency, and concurrency |

---

## 2. Monitoring & System Health Dashboard
- **Public Liveness / Readiness:** `GET /health` and `GET /api/health` — reports live Backend, Database, Redis, and S3 connectivity (never returns secrets).
- **Authenticated Connectivity Probe:** `GET /v1/health/connections` and `POST /v1/health/connections/test` (`org:write` required) — actively probes DB read/write/delete, storage round-trip, S3 `head_bucket`, Redis `PING`, Firebase, Stripe, Gemini, Anthropic, and OpenAI.
- **Authenticated Runtime Telemetry:** `GET /v1/health/metrics` (`org:read` required) — returns uptime, total requests, status-class distribution (`2xx`/`4xx`/`5xx`), error rate %, avg/P50/P95/max latency, top 10 failed endpoints, and last 20 failed request records (correlation IDs only — never bodies, tokens, or keys).
- **UI Location:** **Settings → System, Database & AI Provider Connectivity** (includes live **API Runtime Telemetry** metrics cards).

---

## 3. Structured Logging & Alert Thresholds
All API requests (except `/health` and `/api/health`) emit single-line JSON logs:
```json
{"event":"http_request","method":"GET","path":"/v1/projects","status":200,"duration_ms":6.7,"correlation_id":"..."}
```
**Recommended alert thresholds in production (Grafana / Datadog / CloudWatch):**
- `5xx` error rate > **1%** over 5 minutes → page on-call.
- `/api/health` `database_status != "Connected"` → critical alert.
- P95 latency > **1,000 ms** on non-simulation endpoints for 10 minutes → warning.
- Disk usage > **80%** on DB/backup volumes → warning.
- Failed backup cron exit code `!= 0` → critical alert.

---

## 4. Dependency & Vulnerability Schedule
- **Weekly (automated in CI):**
  - Frontend: `cd apps/web && npm audit --audit-level=high`
  - Backend: `apps/api/.venv/Scripts/python.exe -m pip check`
  - Full audit: `npm run audit:sys`
- **Monthly:** Review outdated Python & npm packages in staging before bumping lockfiles. Re-run `npm test` and `npm run build` after any upgrade.
- **Quarterly:** Rotate API keys & `JWT_SECRET_KEY`, run a restore drill using `BACKUP_AND_RECOVERY.md`, review organization RBAC members & audit logs.

---

## 5. Automated Backup Scheduling
### Windows Task Scheduler (Local / Windows Host)
- Action: `d:\Futurescape\apps\api\.venv\Scripts\python.exe`
- Arguments: `d:\Futurescape\scripts\backup_db.py backup --keep 14`
- Schedule: Daily at `02:00` local time.

### Linux / Cron (Production PostgreSQL)
```cron
0 2 * * * pg_dump -Fc "$DATABASE_URL" > /backups/futurescape-$(date +\%Y\%m\%d).dump && find /backups -name 'futurescape-*.dump' -mtime +14 -delete
```
*(Mirror backups off-host to encrypted private S3 with lifecycle retention.)*

---

## 6. Incident Triage Playbook
1. Capture the `X-Correlation-Id` from the failing API response or Settings telemetry panel.
2. Search structured API logs by `correlation_id`.
3. Check `GET /api/health` and Settings → **Test Live Connections**.
4. Verify disk space, DB WAL status, and active process count.
5. Never expose `.env`, stack traces, or raw tokens when sharing incident reports.
