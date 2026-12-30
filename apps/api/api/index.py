"""Vercel Python Serverless ASGI entry point for FutureScape API.

IMPORTANT COMPATIBILITY NOTE:
Vercel Python serverless functions enforce a 250 MB unzipped bundle limit and
ephemeral read-only filesystem (except /tmp), which cannot run persistent SQLite
files or long-running background workers (`apps/worker/worker.py`).

Because FutureScape's full engine depends on NumPy, Pandas, SciPy, scikit-learn,
ReportLab, openpyxl, Firebase Admin, and boto3, deploy the production API on a
native Python host (Render, Railway, Fly.io, or VM) using:
    uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 2
"""
from __future__ import annotations

import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.main import app  # noqa: E402, F401
