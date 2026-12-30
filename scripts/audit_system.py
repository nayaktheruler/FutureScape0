"""Futurescape — Repeatable Maintenance, Security & DB Audit Script."""
from __future__ import annotations

import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
DB_PATH = REPO_ROOT / "data" / "futurescape.db"


def audit_db() -> dict:
    if not DB_PATH.exists():
        return {"ok": False, "error": "DB not found"}
    con = sqlite3.connect(str(DB_PATH))
    try:
        cur = con.cursor()
        integrity = cur.execute("PRAGMA integrity_check").fetchone()[0]
        fk_violations = len(cur.execute("PRAGMA foreign_key_check").fetchall())
        journal = cur.execute("PRAGMA journal_mode").fetchone()[0]
        alembic = [r[0] for r in cur.execute("SELECT version_num FROM alembic_version").fetchall()]
        tables = [
            r[0]
            for r in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        counts = {t: cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
        indexes = cur.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index'").fetchone()[0]
        dup_emails = cur.execute(
            "SELECT COUNT(*) FROM (SELECT LOWER(email) FROM users GROUP BY LOWER(email) HAVING COUNT(*) > 1)"
        ).fetchone()[0]
        orphan_members = cur.execute(
            "SELECT COUNT(*) FROM organization_members m LEFT JOIN organizations o ON m.organization_id=o.id WHERE o.id IS NULL"
        ).fetchone()[0]
        orphan_projects = cur.execute(
            "SELECT COUNT(*) FROM projects p LEFT JOIN organizations o ON p.organization_id=o.id WHERE o.id IS NULL"
        ).fetchone()[0]
        return {
            "ok": integrity == "ok" and fk_violations == 0 and dup_emails == 0 and orphan_members == 0 and orphan_projects == 0,
            "size_bytes": DB_PATH.stat().st_size,
            "journal_mode": journal,
            "integrity_check": integrity,
            "fk_violations": fk_violations,
            "alembic_revisions": alembic,
            "table_count": len(tables),
            "index_count": indexes,
            "total_rows": sum(counts.values()),
            "non_empty_tables": {k: v for k, v in counts.items() if v > 0},
            "duplicate_user_emails": dup_emails,
            "orphan_memberships": orphan_members,
            "orphan_projects": orphan_projects,
        }
    finally:
        con.close()


def scan_secrets() -> dict:
    rx = re.compile(
        r"sk-ant-[A-Za-z0-9]{10,}|sk-proj-[A-Za-z0-9]{10,}|sk_test_[A-Za-z0-9]{10,}|"
        r"sk_live_[A-Za-z0-9]{10,}|AQ\.[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|BEGIN (RSA |EC )?PRIVATE KEY"
    )
    skip_dirs = {"node_modules", ".venv", ".next", ".next-dev", "__pycache__", ".pytest_cache", "data"}
    allowed_exts = {".py", ".ts", ".tsx", ".js", ".mjs", ".yml", ".yaml", ".json", ".md", ".example"}
    hits = []
    files_scanned = 0
    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fn in files:
            if fn in (".env", ".env.local", "package-lock.json"):
                continue
            if pathlib.Path(fn).suffix in allowed_exts:
                p = pathlib.Path(root) / fn
                files_scanned += 1
                try:
                    txt = p.read_text(encoding="utf-8", errors="ignore")
                    if rx.search(txt):
                        hits.append(str(p.relative_to(REPO_ROOT)))
                except OSError:
                    pass
    return {"ok": len(hits) == 0, "files_scanned": files_scanned, "hits": hits}


def check_outdated_python() -> dict:
    py = sys.executable
    res = subprocess.run([py, "-m", "pip", "list", "--outdated", "--format=json"], capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        return {"ok": False, "error": res.stderr[:200]}
    pkgs = json.loads(res.stdout or "[]")
    return {
        "outdated_count": len(pkgs),
        "sample": [f"{p['name']} {p['version']} -> {p['latest_version']}" for p in pkgs[:20]],
    }


def main() -> None:
    report = {
        "database": audit_db(),
        "secret_scan": scan_secrets(),
        "python_outdated": check_outdated_python(),
    }
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["database"]["ok"] and report["secret_scan"]["ok"] else 1)


if __name__ == "__main__":
    main()
