from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.storage import storage
from app.engine.simulator import (
    ENGINE_VERSION,
    run_deterministic,
    run_monte_carlo,
    run_parameter_sweep,
    run_sensitivity_tornado,
)
from app.models.entities import (
    Notification,
    ScenarioSnapshot,
    SimulationArtifact,
    SimulationMetric,
    SimulationRun,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _append_log(run: SimulationRun, level: str, message: str) -> None:
    logs = list(run.logs_json or [])
    logs.append({"ts": _utcnow().isoformat(), "level": level, "message": message})
    run.logs_json = logs


def process_simulation_run(db: Session, run_id: str) -> SimulationRun:
    """Idempotent simulation run executor shared by API dev worker and standalone apps/worker."""
    run = db.query(SimulationRun).filter(SimulationRun.id == run_id).first()
    if not run:
        raise ValueError(f"Simulation run not found: {run_id}")

    # Strict idempotency guard: never overwrite terminal completed/cancelled runs
    if run.status in ("SUCCEEDED", "CANCELLED"):
        return run

    if run.cancel_requested:
        run.status = "CANCELLED"
        run.finished_at = _utcnow()
        _append_log(run, "info", "Run cancelled prior to execution.")
        db.commit()
        return run

    snapshot = db.query(ScenarioSnapshot).filter(ScenarioSnapshot.id == run.scenario_snapshot_id).first()
    if not snapshot:
        run.status = "FAILED"
        run.error_code = "SNAPSHOT_MISSING"
        run.error_message = "Immutable scenario snapshot could not be loaded."
        run.finished_at = _utcnow()
        _append_log(run, "error", run.error_message)
        db.commit()
        return run

    run.attempts += 1
    run.status = "RUNNING"
    run.started_at = _utcnow()
    run.progress_pct = 20
    _append_log(run, "info", f"Starting {run.run_type} simulation (engine v{ENGINE_VERSION}, seed={run.random_seed}, iter={run.iterations}).")
    db.commit()

    t0 = time.monotonic()
    cfg = run.config_json or {}
    horizon = int(cfg.get("horizon_months", 12))
    params = dict(snapshot.resolved_params_json or {})
    constraints = dict(snapshot.constraints_json or {})
    events = list(snapshot.events_json or [])

    try:
        if run.run_type == "monte_carlo":
            result = run_monte_carlo(
                params,
                distributions=snapshot.distributions_json or None,
                horizon_months=horizon,
                iterations=run.iterations,
                seed=run.random_seed,
                correlations=snapshot.correlations_json or None,
                constraints=constraints,
                thresholds=cfg.get("thresholds"),
            )
            summary_for_db = {
                k: v["p50"] for k, v in result["metrics"].items()
            }
            summary_for_db["profit_breach_probability"] = result["metrics"]["total_net_profit"].get("breach_probability", 0.0)
        elif run.run_type == "sensitivity":
            result = run_sensitivity_tornado(
                params,
                horizon_months=horizon,
                target_metric=cfg.get("target_metric", "total_net_profit"),
                swing_pct=float(cfg.get("swing_pct", 0.20)),
                constraints=constraints,
            )
            summary_for_db = dict(result["summary"])
        elif run.run_type == "sweep":
            result = run_parameter_sweep(
                params,
                sweep_param=cfg.get("sweep_param", "price"),
                min_value=cfg.get("min_value"),
                max_value=cfg.get("max_value"),
                steps=int(cfg.get("steps", 11)),
                horizon_months=horizon,
                constraints=constraints,
            )
            summary_for_db = dict(result["summary"])
        else:
            result = run_deterministic(
                params,
                horizon_months=horizon,
                constraints=constraints,
                events=events,
            )
            summary_for_db = dict(result["summary"])

        # Check cancellation after computation
        db.refresh(run)
        if run.cancel_requested:
            run.status = "CANCELLED"
            run.finished_at = _utcnow()
            _append_log(run, "info", "Run cancelled before persisting results.")
            db.commit()
            return run

        run.status = "AGGREGATING"
        run.progress_pct = 85
        _append_log(run, "info", f"Simulation completed in {time.monotonic() - t0:.2f}s. Persisting private artifact.")

        # Persist result JSON privately
        artifact_bytes = json.dumps(result).encode("utf-8")
        key = storage.put_bytes(run.organization_id, "runs", "json", artifact_bytes)
        run.result_artifact_key = key

        db.add(
            SimulationArtifact(
                organization_id=run.organization_id,
                project_id=run.project_id,
                run_id=run.id,
                artifact_type="result_json",
                filename=f"run-{run.id[:8]}.json",
                storage_key=key,
                created_by_user_id=run.created_by_user_id,
            )
        )

        # Clear any partial metrics from a failed prior attempt and persist structured metrics
        db.query(SimulationMetric).filter(SimulationMetric.run_id == run.id).delete()
        if run.run_type == "monte_carlo":
            for mkey, label, unit in [
                ("total_revenue", "Cumulative Revenue", "currency"),
                ("total_net_profit", "Cumulative Net Profit", "currency"),
                ("ending_customers", "Ending Active Customers", "customers"),
                ("ending_cash", "Ending Cash Balance", "currency"),
            ]:
                ms = result["metrics"].get(mkey)
                if ms:
                    db.add(
                        SimulationMetric(
                            organization_id=run.organization_id,
                            run_id=run.id,
                            metric_key=mkey,
                            label=label,
                            unit=unit,
                            value=ms["p50"],
                            p10=ms["p10"],
                            p25=ms["p25"],
                            p50=ms["p50"],
                            p75=ms["p75"],
                            p90=ms["p90"],
                            std=ms["std"],
                            min_val=ms["min"],
                            max_val=ms["max"],
                            breach_probability=ms.get("breach_probability"),
                        )
                    )
        else:
            s_data = result.get("summary", {})
            for mkey, label, unit in [
                ("total_revenue", "Cumulative Revenue", "currency"),
                ("total_gross_profit", "Cumulative Gross Profit", "currency"),
                ("total_net_profit", "Cumulative Net Profit", "currency"),
                ("gross_margin_pct", "Gross Margin", "%"),
                ("net_margin_pct", "Net Margin", "%"),
                ("ending_customers", "Ending Active Customers", "customers"),
                ("ending_cash", "Ending Cash Balance", "currency"),
                ("runway_months", "Cash Runway", "months"),
            ]:
                if mkey in s_data:
                    db.add(
                        SimulationMetric(
                            organization_id=run.organization_id,
                            run_id=run.id,
                            metric_key=mkey,
                            label=label,
                            unit=unit,
                            value=float(s_data[mkey]),
                        )
                    )

        run.metrics_summary_json = summary_for_db
        run.status = "SUCCEEDED"
        run.progress_pct = 100
        run.finished_at = _utcnow()
        _append_log(run, "info", f"Run SUCCEEDED. Artifact stored privately ({len(artifact_bytes)} bytes).")

        db.add(
            Notification(
                organization_id=run.organization_id,
                user_id=run.created_by_user_id,
                title=f"Simulation completed ({run.run_type})",
                body=f"Scenario '{snapshot.scenario_name}' finished with status SUCCEEDED.",
                severity="success",
            )
        )
        db.commit()
        return run

    except ValueError as exc:
        run.status = "VALIDATION_FAILED"
        run.error_code = "INVALID_PARAMETERS"
        run.error_message = str(exc)
        run.finished_at = _utcnow()
        _append_log(run, "error", str(exc))
        db.commit()
        return run
    except Exception as exc:
        run.status = "FAILED"
        run.error_code = "ENGINE_ERROR"
        run.error_message = str(exc)
        run.finished_at = _utcnow()
        _append_log(run, "error", f"Execution error: {exc}")
        db.commit()
        return run


def enqueue_simulation_run(run_id: str) -> str:
    """Enqueue run to Redis when configured, otherwise execute via local dev worker fallback."""
    settings = get_settings()
    if settings.REDIS_URL:
        try:
            import redis
            r = redis.from_url(settings.REDIS_URL)
            r.rpush("futurescape:simulation_queue", run_id)
            return "redis"
        except Exception:
            pass

    if settings.RUN_SYNC_DEV_FALLBACK:
        db = SessionLocal()
        try:
            process_simulation_run(db, run_id)
        finally:
            db.close()
        return "inline_dev"

    def _bg():
        db = SessionLocal()
        try:
            process_simulation_run(db, run_id)
        finally:
            db.close()

    threading.Thread(target=_bg, daemon=True).start()
    return "thread_dev"
