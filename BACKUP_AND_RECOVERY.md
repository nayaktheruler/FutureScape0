# Futurescape — Backup & Recovery Guide

## 1. Automated Backup Utility (`scripts/backup_db.py`)
Futurescape includes an atomic, WAL-safe SQLite backup & verification utility that **never locks or modifies the live database**.

### Commands
```powershell
# Create an atomic online backup + SHA-256 metadata file (keeps latest 14 backups)
npm run backup:db

# Verify integrity, foreign-key constraints, and SHA-256 checksum
d:\Futurescape\apps\api\.venv\Scripts\python.exe d:\Futurescape\scripts\backup_db.py verify <path-to-backup.db>

# List stored backups
d:\Futurescape\apps\api\.venv\Scripts\python.exe d:\Futurescape\scripts\backup_db.py list

# Safely restore to a NEW target file (refuses to overwrite existing file unless --force)
d:\Futurescape\apps\api\.venv\Scripts\python.exe d:\Futurescape\scripts\backup_db.py restore <path-to-backup.db> --target <dest.db>
```

---

## 2. Verified Backup & Restore Drill (2026-12-26)
- **Source DB:** `d:\Futurescape\data\futurescape.db` (`950,272` bytes, WAL mode, Alembic revision `0003_viability_and_stocks`)
- **Backup Created:** `d:\Futurescape\data\backups\futurescape-20261226T083542Z.db` (`950,272` bytes)
- **SHA-256:** `bb247937642b5c20fb0247fc0a546867667eb934ecf23d3d36c56a94233939a6`
- **Checksum Verification:** `checksum_match: true`
- **Restore Drill Target:** `%TEMP%\futurescape_restore_test.db` (cleaned up after drill)
- **Restore Result:** `integrity_check: ok`, `50` tables, `275` total rows — **exact match** with live database. Zero live user data modified.

---

## 3. Production Recovery Procedure (SQLite Dev / Single-Host)
1. Stop running Futurescape API & worker processes (`Ctrl+C` or stop service).
2. Copy the current live DB (`data/futurescape.db`, `-wal`, `-shm`) to a safe incident archive folder.
3. Verify the target backup: `python scripts/backup_db.py verify data/backups/futurescape-<TIMESTAMP>.db`.
4. Restore: `python scripts/backup_db.py restore data/backups/futurescape-<TIMESTAMP>.db --target data/futurescape.db --force`.
5. Restart stack (`npm run dev`) and confirm `GET /api/health` returns `database_status: "Connected"`.

---

## 4. Production Recovery Procedure (PostgreSQL)
```bash
# Backup (custom compressed format)
pg_dump -Fc "$DATABASE_URL" -f futurescape-$(date +%Y%m%dT%H%M%SZ).dump

# Verify dump catalog
pg_restore --list futurescape-<TIMESTAMP>.dump | head -n 30

# Restore into a clean target database
createdb futurescape_restored
pg_restore --no-owner --role=futurescape -d futurescape_restored futurescape-<TIMESTAMP>.dump

# Verify migrations & row counts
alembic upgrade head
```

---

## 5. Legacy Orphan Rows Cleanup Reference (Optional — Requires Owner Approval)
Our audit found **60 dangling foreign-key rows** in the local SQLite database belonging solely to a previously deleted test organization (`6d27518f-f9de-4b57-a6ec-dcc0af9df86c`). All 3 active organizations (`Northstar Goods Co. [SYNTHETIC DEMO]`, `xyz@ltd`, `acme pvt.ltd`) and all 4 users are **100% intact**.

Per strict data-preservation rules, **no rows were deleted automatically**. Because a verified backup now exists (`data/backups/futurescape-20261226T083542Z.db`), if you want to remove those legacy orphan rows later, run inside a transaction after confirming the ID:
```sql
BEGIN;
DELETE FROM model_edges WHERE organization_id = '6d27518f-f9de-4b57-a6ec-dcc0af9df86c';
DELETE FROM model_variables WHERE organization_id = '6d27518f-f9de-4b57-a6ec-dcc0af9df86c';
DELETE FROM model_versions WHERE organization_id = '6d27518f-f9de-4b57-a6ec-dcc0af9df86c';
DELETE FROM models WHERE organization_id = '6d27518f-f9de-4b57-a6ec-dcc0af9df86c';
DELETE FROM scenarios WHERE organization_id = '6d27518f-f9de-4b57-a6ec-dcc0af9df86c';
DELETE FROM subscriptions WHERE organization_id = '6d27518f-f9de-4b57-a6ec-dcc0af9df86c';
DELETE FROM audit_events WHERE organization_id = '6d27518f-f9de-4b57-a6ec-dcc0af9df86c';
DELETE FROM organization_members WHERE organization_id = '6d27518f-f9de-4b57-a6ec-dcc0af9df86c';
COMMIT;
PRAGMA foreign_key_check;
```

---

## 6. Recovery Objectives (Target)
| Metric | Local Dev (SQLite) | Production Target (PostgreSQL + S3) |
| --- | --- | --- |
| RPO (max data loss) | 24 hours (daily backup) | ≤ 15 minutes (WAL/PITR archiving) |
| RTO (recovery time) | < 5 minutes | < 30 minutes |
| Backup Retention | 14 daily snapshots | 30 daily + 12 monthly encrypted off-site |
