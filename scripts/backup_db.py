"""Futurescape — Atomic Database Backup, Integrity Verification & Restore Utility.

Usage:
    python scripts/backup_db.py backup                 Create an atomic online backup + checksum
    python scripts/backup_db.py verify <backup.db>     Verify SQLite integrity & FK constraints
    python scripts/backup_db.py restore <backup.db> --target <dest.db>
                                                       Safely restore backup to target path
    python scripts/backup_db.py list                   List available backups & sizes

Notes:
- Uses SQLite's online backup API (`Connection.backup`), which is safe even when
  the live API server is running in WAL mode.
- Never modifies or deletes the live production database during `backup` or `verify`.
- `restore` refuses to overwrite an existing live file unless `--force` is passed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = REPO_ROOT / "data" / "futurescape.db"
DEFAULT_BACKUP_DIR = REPO_ROOT / "data" / "backups"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_db_integrity(path: Path) -> Dict[str, Any]:
    con = sqlite3.connect(str(path))
    try:
        cur = con.cursor()
        integrity = cur.execute("PRAGMA integrity_check").fetchone()[0]
        fk_violations = cur.execute("PRAGMA foreign_key_check").fetchall()
        tables = [
            r[0]
            for r in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        row_counts = {}
        for t in tables:
            row_counts[t] = cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        alembic = []
        if "alembic_version" in tables:
            alembic = [r[0] for r in cur.execute("SELECT version_num FROM alembic_version").fetchall()]
        return {
            "ok": integrity == "ok" and len(fk_violations) == 0,
            "integrity_check": integrity,
            "fk_violations": len(fk_violations),
            "table_count": len(tables),
            "total_rows": sum(row_counts.values()),
            "alembic_revisions": alembic,
            "non_empty_tables": {k: v for k, v in row_counts.items() if v > 0},
        }
    finally:
        con.close()


def cmd_backup(source: Path, backup_dir: Path, keep_last: int) -> int:
    if not source.exists():
        print(json.dumps({"ok": False, "error": f"Source database not found: {source}"}))
        return 1
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = backup_dir / f"futurescape-{ts}.db"

    src_con = sqlite3.connect(str(source), timeout=10.0)
    dst_con = sqlite3.connect(str(dest))
    try:
        src_con.backup(dst_con)
        dst_con.commit()
    finally:
        dst_con.close()
        src_con.close()

    digest = sha256_file(dest)
    integrity = check_db_integrity(dest)
    meta = {
        "backup_file": str(dest),
        "created_at_utc": ts,
        "size_bytes": dest.stat().st_size,
        "sha256": digest,
        "verification": integrity,
    }
    meta_path = dest.with_suffix(".db.meta.json")
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    # Apply retention pruning (only removes older backups beyond keep_last)
    if keep_last > 0:
        backups = sorted(backup_dir.glob("futurescape-*.db"))
        for old in backups[:-keep_last]:
            try:
                old.unlink()
                old_meta = old.with_suffix(".db.meta.json")
                if old_meta.exists():
                    old_meta.unlink()
            except OSError:
                pass

    print(json.dumps(meta, indent=2))
    return 0 if integrity["ok"] else 1


def cmd_verify(backup_path: Path) -> int:
    if not backup_path.exists():
        print(json.dumps({"ok": False, "error": f"Backup file not found: {backup_path}"}))
        return 1
    integrity = check_db_integrity(backup_path)
    meta_path = backup_path.with_suffix(".db.meta.json")
    checksum_ok = None
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        actual_sha = sha256_file(backup_path)
        checksum_ok = actual_sha == meta.get("sha256")
    out = {
        "ok": integrity["ok"] and (checksum_ok is not False),
        "backup_file": str(backup_path),
        "size_bytes": backup_path.stat().st_size,
        "checksum_match": checksum_ok,
        "verification": integrity,
    }
    print(json.dumps(out, indent=2))
    return 0 if out["ok"] else 1


def cmd_restore(backup_path: Path, target_path: Path, force: bool) -> int:
    if not backup_path.exists():
        print(json.dumps({"ok": False, "error": f"Backup file not found: {backup_path}"}))
        return 1
    if target_path.exists() and not force:
        print(json.dumps({"ok": False, "error": f"Target already exists: {target_path}. Pass --force to overwrite."}))
        return 1
    target_path.parent.mkdir(parents=True, exist_ok=True)
    src_con = sqlite3.connect(str(backup_path))
    dst_con = sqlite3.connect(str(target_path))
    try:
        src_con.backup(dst_con)
        dst_con.commit()
    finally:
        dst_con.close()
        src_con.close()
    integrity = check_db_integrity(target_path)
    print(json.dumps({"ok": integrity["ok"], "restored_to": str(target_path), "verification": integrity}, indent=2))
    return 0 if integrity["ok"] else 1


def cmd_list(backup_dir: Path) -> int:
    if not backup_dir.exists():
        print(json.dumps({"backups": []}))
        return 0
    items = []
    for f in sorted(backup_dir.glob("futurescape-*.db"), reverse=True):
        meta_path = f.with_suffix(".db.meta.json")
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        items.append({"file": f.name, "size_bytes": f.stat().st_size, "sha256": meta.get("sha256"), "created_at_utc": meta.get("created_at_utc")})
    print(json.dumps({"backups": items}, indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Futurescape SQLite backup & recovery tool")
    sub = parser.add_subparsers(dest="command", required=True)

    p_bak = sub.add_parser("backup")
    p_bak.add_argument("--source", type=Path, default=DEFAULT_DB)
    p_bak.add_argument("--dir", type=Path, default=DEFAULT_BACKUP_DIR)
    p_bak.add_argument("--keep", type=int, default=14)

    p_ver = sub.add_parser("verify")
    p_ver.add_argument("backup_file", type=Path)

    p_res = sub.add_parser("restore")
    p_res.add_argument("backup_file", type=Path)
    p_res.add_argument("--target", type=Path, required=True)
    p_res.add_argument("--force", action="store_true")

    p_lst = sub.add_parser("list")
    p_lst.add_argument("--dir", type=Path, default=DEFAULT_BACKUP_DIR)

    args = parser.parse_args()
    if args.command == "backup":
        sys.exit(cmd_backup(args.source, args.dir, args.keep))
    elif args.command == "verify":
        sys.exit(cmd_verify(args.backup_file))
    elif args.command == "restore":
        sys.exit(cmd_restore(args.backup_file, args.target, args.force))
    elif args.command == "list":
        sys.exit(cmd_list(args.dir))


if __name__ == "__main__":
    main()
