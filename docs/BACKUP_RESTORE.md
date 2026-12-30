# Futurescape — Backup & Restore Plan

## 1. Backup Strategy
- **PostgreSQL (Production):** Automated daily encrypted snapshots + continuous WAL archiving for Point-in-Time Recovery (PITR). Retain 30 days.
- **Object Storage (Uploads, Run Artifacts, Reports):** Enable bucket versioning, server-side encryption (SSE-KMS/AES-256), and lifecycle retention rules aligned with tenant `retention_days`.
- **Local Dev (SQLite):** Copy `data/futurescape.db` using SQLite online backup API (`sqlite3 futurescape.db ".backup 'backup.db'"`) — never copy raw `.db` without accounting for `-wal`.

## 2. Target RPO / RTO (Initial Pilot Defaults)
- **RPO (Recovery Point Objective):** ≤ 1 hour (PITR) / ≤ 24 hours (daily snapshot).
- **RTO (Recovery Time Objective):** ≤ 2 hours to restore API + DB + private storage in a clean environment.

## 3. Quarterly Restore Drill Checklist
1. Provision an isolated staging database and storage prefix.
2. Restore latest encrypted DB dump and verify row counts match source (`organizations`, `projects`, `simulation_runs`, `audit_events`).
3. Verify a historical `SUCCEEDED` run artifact JSON loads cleanly and reproduces identical KPIs when re-run with its stored `random_seed`.
4. Record drill duration, issues discovered, and remediation owners.
