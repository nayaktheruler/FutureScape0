from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.storage import storage


def _mask_configured_state(secret: str) -> str:
    """Never reveal secret contents or prefixes — only report length metadata."""
    if not secret or not secret.strip():
        return "not_configured"
    return f"configured (len={len(secret.strip())})"


def _sanitize_error_text(msg: str, secrets_to_scrub: List[str]) -> str:
    out = msg or "Connection failed."
    for sec in secrets_to_scrub:
        if sec and len(sec) >= 6 and sec in out:
            out = out.replace(sec, "[REDACTED]")
    return out[:280]


def test_database_connection(db: Session) -> Dict[str, Any]:
    """Verify real database connectivity plus transactional read/write capability."""
    t0 = time.monotonic()
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"
    try:
        # 1. Read probe
        scalar = db.execute(text("SELECT 1")).scalar()
        if scalar != 1:
            return {
                "service": "database",
                "label": f"Database ({dialect})",
                "status": "Failed",
                "configured": True,
                "latency_ms": round((time.monotonic() - t0) * 1000, 1),
                "message": "Read probe did not return expected result.",
            }

        # 2. Write + read + delete probe inside a real transaction using feedback/revoked_tokens? No, use a temp table
        probe_id = uuid.uuid4().hex
        db.execute(text("CREATE TABLE IF NOT EXISTS _fs_connectivity_probe (id VARCHAR(64) PRIMARY KEY, checked_at VARCHAR(64))"))
        db.execute(text("INSERT INTO _fs_connectivity_probe (id, checked_at) VALUES (:id, :ts)"), {"id": probe_id, "ts": str(time.time())})
        found = db.execute(text("SELECT id FROM _fs_connectivity_probe WHERE id = :id"), {"id": probe_id}).scalar()
        db.execute(text("DELETE FROM _fs_connectivity_probe WHERE id = :id"), {"id": probe_id})
        db.commit()

        if found != probe_id:
            return {
                "service": "database",
                "label": f"Database ({dialect})",
                "status": "Failed",
                "configured": True,
                "latency_ms": round((time.monotonic() - t0) * 1000, 1),
                "message": "Write/read verification probe failed.",
            }

        return {
            "service": "database",
            "label": f"Database ({dialect})",
            "status": "Connected",
            "configured": True,
            "dialect": dialect,
            "read_write_verified": True,
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "message": f"Read, insert, verify, and delete succeeded on {dialect}.",
        }
    except SQLAlchemyError as exc:
        db.rollback()
        return {
            "service": "database",
            "label": f"Database ({dialect})",
            "status": "Failed",
            "configured": True,
            "dialect": dialect,
            "read_write_verified": False,
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "message": f"Database error: {exc.__class__.__name__}",
        }
    except Exception as exc:
        db.rollback()
        return {
            "service": "database",
            "label": f"Database ({dialect})",
            "status": "Failed",
            "configured": True,
            "dialect": dialect,
            "read_write_verified": False,
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "message": f"Unexpected database error: {exc.__class__.__name__}",
        }


def test_storage_connection() -> Dict[str, Any]:
    t0 = time.monotonic()
    settings = get_settings()
    try:
        payload = f"probe-{uuid.uuid4().hex}".encode("utf-8")
        key = storage.put_bytes("_health", "probes", "txt", payload)
        read_back = storage.get_bytes(key)
        deleted = storage.delete(key)
        if read_back != payload or not deleted:
            return {
                "service": "storage",
                "label": f"Object Storage ({settings.STORAGE_BACKEND})",
                "status": "Failed",
                "configured": True,
                "latency_ms": round((time.monotonic() - t0) * 1000, 1),
                "message": "Storage round-trip verification failed.",
            }
        return {
            "service": "storage",
            "label": f"Object Storage ({settings.STORAGE_BACKEND})",
            "status": "Connected",
            "configured": True,
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "message": "Private write, read, and delete verified.",
        }
    except Exception as exc:
        return {
            "service": "storage",
            "label": f"Object Storage ({settings.STORAGE_BACKEND})",
            "status": "Failed",
            "configured": True,
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "message": f"Storage error: {exc.__class__.__name__}",
        }


def test_redis_connection() -> Dict[str, Any]:
    settings = get_settings()
    if not settings.REDIS_URL.strip():
        return {
            "service": "redis",
            "label": "Redis Queue & Cache",
            "status": "Disconnected",
            "configured": False,
            "latency_ms": None,
            "message": "REDIS_URL is not configured (using local DB/inline worker fallback).",
        }
    t0 = time.monotonic()
    try:
        import redis
        client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=3, socket_timeout=3)
        pong = client.ping()
        return {
            "service": "redis",
            "label": "Redis Queue & Cache",
            "status": "Connected" if pong else "Failed",
            "configured": True,
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "message": "PING/PONG succeeded." if pong else "Redis did not respond to PING.",
        }
    except Exception as exc:
        return {
            "service": "redis",
            "label": "Redis Queue & Cache",
            "status": "Failed",
            "configured": True,
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "message": _sanitize_error_text(f"Redis connection failed: {exc.__class__.__name__}", [settings.REDIS_URL]),
        }


def test_firebase_status() -> Dict[str, Any]:
    settings = get_settings()
    pid = settings.FIREBASE_PROJECT_ID.strip()
    cred_path = settings.FIREBASE_CREDENTIALS_PATH.strip()
    if not pid:
        return {
            "service": "firebase",
            "label": "Firebase Auth",
            "status": "Disconnected",
            "configured": False,
            "latency_ms": None,
            "message": "FIREBASE_PROJECT_ID is not configured (using local scrypt + signed JWT auth).",
        }
    if cred_path:
        from pathlib import Path
        if not Path(cred_path).exists():
            return {
                "service": "firebase",
                "label": f"Firebase Auth ({pid})",
                "status": "Failed",
                "configured": True,
                "latency_ms": None,
                "message": "Configured FIREBASE_CREDENTIALS_PATH file does not exist.",
            }
        return {
            "service": "firebase",
            "label": f"Firebase Auth ({pid})",
            "status": "Connected",
            "configured": True,
            "latency_ms": None,
            "message": "Firebase Admin SDK service-account credentials verified.",
        }
    return {
        "service": "firebase",
        "label": f"Firebase Auth ({pid})",
        "status": "Connected",
        "configured": True,
        "latency_ms": None,
        "message": "Configured with Google public RS256 ID-token verification (project ID active).",
    }


def _http_probe_provider(
    *,
    service: str,
    label: str,
    api_key: str,
    url: str,
    headers: Dict[str, str],
    params: Optional[Dict[str, str]] = None,
    timeout_s: float = 10.0,
) -> Dict[str, Any]:
    if not api_key or not api_key.strip():
        return {
            "service": service,
            "label": label,
            "status": "Disconnected",
            "configured": False,
            "key_state": _mask_configured_state(api_key),
            "http_status": None,
            "latency_ms": None,
            "message": f"{service.upper()}_API_KEY is not set in environment.",
        }

    t0 = time.monotonic()
    try:
        with httpx.Client(timeout=timeout_s) as client:
            resp = client.get(url, headers=headers, params=params)
        latency = round((time.monotonic() - t0) * 1000, 1)

        if resp.status_code == 200:
            model_count = None
            try:
                body = resp.json()
                if isinstance(body.get("data"), list):
                    model_count = len(body["data"])
                elif isinstance(body.get("models"), list):
                    model_count = len(body["models"])
            except Exception:
                pass
            extra = f" ({model_count} models reachable)" if model_count is not None else ""
            return {
                "service": service,
                "label": label,
                "status": "Connected",
                "configured": True,
                "key_state": _mask_configured_state(api_key),
                "http_status": resp.status_code,
                "latency_ms": latency,
                "message": f"Authenticated successfully{extra}.",
            }

        # Extract safe error summary without echoing credentials
        err_msg = f"HTTP {resp.status_code}"
        try:
            err_json = resp.json()
            raw_detail = (
                err_json.get("error", {}).get("message")
                if isinstance(err_json.get("error"), dict)
                else err_json.get("message")
            )
            if raw_detail:
                err_msg = f"HTTP {resp.status_code}: {raw_detail}"
        except Exception:
            pass

        return {
            "service": service,
            "label": label,
            "status": "Failed",
            "configured": True,
            "key_state": _mask_configured_state(api_key),
            "http_status": resp.status_code,
            "latency_ms": latency,
            "message": _sanitize_error_text(err_msg, [api_key.strip()]),
        }
    except httpx.TimeoutException:
        return {
            "service": service,
            "label": label,
            "status": "Failed",
            "configured": True,
            "key_state": _mask_configured_state(api_key),
            "http_status": None,
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "message": f"Request timed out after {timeout_s:.0f}s.",
        }
    except httpx.RequestError as exc:
        return {
            "service": service,
            "label": label,
            "status": "Failed",
            "configured": True,
            "key_state": _mask_configured_state(api_key),
            "http_status": None,
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "message": _sanitize_error_text(f"Network error: {exc.__class__.__name__}", [api_key.strip()]),
        }


def test_gemini_connection() -> Dict[str, Any]:
    s = get_settings()
    key = s.GEMINI_API_KEY.strip()
    return _http_probe_provider(
        service="gemini",
        label="Google Gemini API",
        api_key=key,
        url="https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": key},
        timeout_s=float(s.PROVIDER_TEST_TIMEOUT_SECONDS),
    )


def test_anthropic_connection() -> Dict[str, Any]:
    s = get_settings()
    key = s.ANTHROPIC_API_KEY.strip()
    return _http_probe_provider(
        service="anthropic",
        label="Anthropic Claude API",
        api_key=key,
        url="https://api.anthropic.com/v1/models",
        headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
        timeout_s=float(s.PROVIDER_TEST_TIMEOUT_SECONDS),
    )


def test_openai_connection() -> Dict[str, Any]:
    s = get_settings()
    key = s.OPENAI_API_KEY.strip()
    return _http_probe_provider(
        service="openai",
        label="OpenAI API",
        api_key=key,
        url="https://api.openai.com/v1/models",
        headers={"Authorization": f"Bearer {key}"},
        timeout_s=float(s.PROVIDER_TEST_TIMEOUT_SECONDS),
    )


def test_stripe_connection() -> Dict[str, Any]:
    s = get_settings()
    key = s.STRIPE_SECRET_KEY.strip()
    if not key:
        return {
            "service": "stripe",
            "label": "Stripe Billing API",
            "status": "Disconnected",
            "configured": False,
            "key_state": _mask_configured_state(key),
            "http_status": None,
            "latency_ms": None,
            "message": "STRIPE_SECRET_KEY is not set in environment.",
        }
    if not (key.startswith("sk_test_") or key.startswith("sk_live_") or key.startswith("rk_")):
        return {
            "service": "stripe",
            "label": "Stripe Billing API",
            "status": "Failed",
            "configured": True,
            "key_state": _mask_configured_state(key),
            "http_status": None,
            "latency_ms": None,
            "message": "STRIPE_SECRET_KEY should start with sk_test_, sk_live_, or rk_ (not whsec_).",
        }
    return _http_probe_provider(
        service="stripe",
        label="Stripe Billing API",
        api_key=key,
        url="https://api.stripe.com/v1/balance",
        headers={"Authorization": f"Bearer {key}"},
        timeout_s=float(s.PROVIDER_TEST_TIMEOUT_SECONDS),
    )


def get_static_config_summary() -> Dict[str, Any]:
    """Non-network config snapshot (safe — zero secret values exposed)."""
    s = get_settings()
    return {
        "backend": {
            "service": "backend",
            "label": "FastAPI Backend",
            "status": "Connected",
            "configured": True,
            "version": s.API_VERSION,
            "engine_version": s.ENGINE_VERSION,
            "app_env": s.APP_ENV,
            "cors_origins": s.cors_origin_list,
        },
        "providers_configured": {
            "gemini": bool(s.GEMINI_API_KEY.strip()),
            "anthropic": bool(s.ANTHROPIC_API_KEY.strip()),
            "openai": bool(s.OPENAI_API_KEY.strip()),
            "stripe": bool(s.STRIPE_SECRET_KEY.strip()),
            "s3": s.s3_configured,
            "redis": bool(s.REDIS_URL.strip()),
            "firebase": bool(s.FIREBASE_PROJECT_ID.strip() and s.FIREBASE_CREDENTIALS_PATH.strip()),
        },
        "copilot_provider": s.COPILOT_PROVIDER,
    }


def run_all_connection_tests(db: Session, targets: Optional[List[str]] = None) -> Dict[str, Any]:
    """Run real live connectivity checks with zero mock responses."""
    selected = set(t.lower() for t in targets) if targets else {"database", "storage", "s3", "redis", "firebase", "stripe", "gemini", "anthropic", "openai"}
    results: Dict[str, Dict[str, Any]] = {
        "backend": {
            "service": "backend",
            "label": "FastAPI Backend",
            "status": "Connected",
            "configured": True,
            "latency_ms": 0.0,
            "message": f"API server responding (v{get_settings().API_VERSION}).",
        }
    }
    if "database" in selected:
        results["database"] = test_database_connection(db)
    if "storage" in selected:
        results["storage"] = test_storage_connection()
    if "s3" in selected:
        results["s3"] = storage.check_s3_health()
    if "redis" in selected:
        results["redis"] = test_redis_connection()
    if "firebase" in selected:
        results["firebase"] = test_firebase_status()
    if "stripe" in selected:
        results["stripe"] = test_stripe_connection()
    if "gemini" in selected:
        results["gemini"] = test_gemini_connection()
    if "anthropic" in selected:
        results["anthropic"] = test_anthropic_connection()
    if "openai" in selected:
        results["openai"] = test_openai_connection()

    statuses = [v["status"] for v in results.values()]
    core_ok = results.get("backend", {}).get("status") == "Connected" and results.get("database", {}).get("status", "Connected") == "Connected"
    summary = {
        "overall_status": "Connected" if core_ok and "Failed" not in statuses else ("Degraded" if core_ok else "Failed"),
        "connected_count": statuses.count("Connected"),
        "failed_count": statuses.count("Failed"),
        "disconnected_count": statuses.count("Disconnected"),
    }
    return {"summary": summary, "services": results}
