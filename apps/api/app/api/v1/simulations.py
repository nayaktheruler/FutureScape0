from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, record_audit
from app.core.errors import api_error
from app.core.rate_limit import rate_limiter
from app.core.rbac import PLAN_LIMITS
from app.core.security import generate_opaque_token, sha256_hex
from app.core.storage import storage
from app.engine.simulator import ENGINE_VERSION, explain_scenario_delta
from app.models.entities import (
    CopilotLog,
    ModelVariable,
    ModelVersion,
    Project,
    Scenario,
    ScenarioSnapshot,
    SimulationArtifact,
    SimulationMetric,
    SimulationModel,
    SimulationRun,
    Subscription,
    UsageRecord,
)
from app.services.copilot import execute_copilot_request
from app.services.queue import enqueue_simulation_run
from app.services.reports import generate_decision_brief_pdf, generate_run_csv_report


router = APIRouter(tags=["scenarios-runs-copilot"])


def _verify_project(db: Session, org_id: str, project_id: str) -> Project:
    p = db.query(Project).filter(Project.id == project_id, Project.organization_id == org_id).first()
    if not p:
        raise api_error(404, "PROJECT_NOT_FOUND", "Project not found in your organization.")
    return p


def _resolve_params(db: Session, mv: ModelVersion, overrides: Dict[str, float]) -> Dict[str, float]:
    vars_db = db.query(ModelVariable).filter(ModelVariable.model_version_id == mv.id).all()
    base: Dict[str, float] = {}
    for v in vars_db:
        if v.default_value is not None:
            base[v.variable_key] = float(v.default_value)
    for k, val in (overrides or {}).items():
        if val is not None:
            base[k] = float(val)
    return base


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------
@router.get("/scenarios")
def list_scenarios(
    project_id: Optional[str] = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("scenario:read")
    q = db.query(Scenario).filter(Scenario.organization_id == ctx.org_id)
    if project_id:
        q = q.filter(Scenario.project_id == project_id)
    items = q.order_by(Scenario.is_baseline.desc(), Scenario.created_at.asc()).all()
    out = []
    for s in items:
        latest_run = (
            db.query(SimulationRun)
            .filter(SimulationRun.scenario_id == s.id, SimulationRun.status == "SUCCEEDED")
            .order_by(SimulationRun.created_at.desc())
            .first()
        )
        out.append(
            {
                "id": s.id,
                "project_id": s.project_id,
                "model_version_id": s.model_version_id,
                "dataset_version_id": s.dataset_version_id,
                "name": s.name,
                "description": s.description,
                "scenario_type": s.scenario_type,
                "is_baseline": s.is_baseline,
                "parameter_overrides": s.parameter_overrides_json or {},
                "distributions": s.distributions_json or {},
                "correlations": s.correlations_json or [],
                "constraints": s.constraints_json or {},
                "events": s.events_json or [],
                "latest_run": {
                    "id": latest_run.id,
                    "run_type": latest_run.run_type,
                    "status": latest_run.status,
                    "metrics_summary": latest_run.metrics_summary_json or {},
                    "random_seed": latest_run.random_seed,
                    "created_at": latest_run.created_at.isoformat(),
                }
                if latest_run
                else None,
                "created_at": s.created_at.isoformat(),
            }
        )
    return {"scenarios": out}


class ScenarioCreateRequest(BaseModel):
    model_version_id: Optional[str] = None
    dataset_version_id: Optional[str] = None
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    scenario_type: str = Field(default="custom", pattern="^(baseline|optimistic|downside|stress_test|custom)$")
    is_baseline: bool = False
    parameter_overrides: Dict[str, float] = Field(default_factory=dict)
    distributions: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    correlations: List[Dict[str, Any]] = Field(default_factory=list)
    constraints: Dict[str, Any] = Field(default_factory=dict)
    events: List[Dict[str, Any]] = Field(default_factory=list)


class ScenarioUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    scenario_type: Optional[str] = None
    parameter_overrides: Optional[Dict[str, float]] = None
    distributions: Optional[Dict[str, Dict[str, Any]]] = None
    correlations: Optional[List[Dict[str, Any]]] = None
    constraints: Optional[Dict[str, Any]] = None
    events: Optional[List[Dict[str, Any]]] = None


@router.post("/projects/{project_id}/scenarios", status_code=201)
def create_scenario(
    project_id: str,
    payload: ScenarioCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("scenario:write")
    proj = _verify_project(db, ctx.org_id, project_id)
    mv_id = payload.model_version_id
    if not mv_id:
        m = db.query(SimulationModel).filter(SimulationModel.project_id == proj.id, SimulationModel.organization_id == ctx.org_id).first()
        if not m or not m.active_version_id:
            raise api_error(400, "NO_MODEL", "Project does not have a simulation model yet.")
        mv_id = m.active_version_id

    mv = db.query(ModelVersion).filter(ModelVersion.id == mv_id, ModelVersion.organization_id == ctx.org_id).first()
    if not mv:
        raise api_error(404, "MODEL_VERSION_NOT_FOUND", "Model version not found.")

    s = Scenario(
        organization_id=ctx.org_id,
        project_id=proj.id,
        model_version_id=mv.id,
        dataset_version_id=payload.dataset_version_id,
        name=payload.name.strip(),
        description=payload.description,
        scenario_type=payload.scenario_type,
        is_baseline=payload.is_baseline,
        parameter_overrides_json=payload.parameter_overrides,
        distributions_json=payload.distributions,
        correlations_json=payload.correlations,
        constraints_json=payload.constraints,
        events_json=payload.events,
        created_by_user_id=ctx.user.id,
    )
    db.add(s)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="scenario.created",
        entity_type="scenario",
        entity_id=s.id,
        actor=ctx.user,
        metadata={"name": s.name, "overrides": payload.parameter_overrides},
        request=request,
    )
    db.commit()
    return {"id": s.id, "name": s.name, "scenario_type": s.scenario_type, "parameter_overrides": s.parameter_overrides_json}


@router.patch("/scenarios/{scenario_id}")
def update_scenario(
    scenario_id: str,
    payload: ScenarioUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("scenario:write")
    s = db.query(Scenario).filter(Scenario.id == scenario_id, Scenario.organization_id == ctx.org_id).first()
    if not s:
        raise api_error(404, "SCENARIO_NOT_FOUND", "Scenario not found.")
    if payload.name is not None:
        s.name = payload.name.strip()
    if payload.description is not None:
        s.description = payload.description
    if payload.scenario_type is not None:
        s.scenario_type = payload.scenario_type
    if payload.parameter_overrides is not None:
        s.parameter_overrides_json = payload.parameter_overrides
    if payload.distributions is not None:
        s.distributions_json = payload.distributions
    if payload.correlations is not None:
        s.correlations_json = payload.correlations
    if payload.constraints is not None:
        s.constraints_json = payload.constraints
    if payload.events is not None:
        s.events_json = payload.events
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="scenario.updated",
        entity_type="scenario",
        entity_id=s.id,
        actor=ctx.user,
        metadata={"name": s.name},
        request=request,
    )
    db.commit()
    return {"id": s.id, "name": s.name, "parameter_overrides": s.parameter_overrides_json}


@router.delete("/scenarios/{scenario_id}")
def delete_scenario(
    scenario_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("scenario:write")
    s = db.query(Scenario).filter(Scenario.id == scenario_id, Scenario.organization_id == ctx.org_id).first()
    if not s:
        raise api_error(404, "SCENARIO_NOT_FOUND", "Scenario not found.")
    if s.is_baseline:
        raise api_error(400, "CANNOT_DELETE_BASELINE", "Cannot delete the baseline scenario.")
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="scenario.deleted",
        entity_type="scenario",
        entity_id=s.id,
        actor=ctx.user,
        metadata={"name": s.name},
        request=request,
    )
    db.delete(s)
    db.commit()
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Simulation Runs
# ---------------------------------------------------------------------------
class RunCreateRequest(BaseModel):
    run_type: str = Field(default="deterministic", pattern="^(deterministic|monte_carlo|sensitivity|sweep)$")
    iterations: int = Field(default=1000, ge=1, le=25000)
    random_seed: int = Field(default=42, ge=0, le=2**31 - 1)
    horizon_months: int = Field(default=12, ge=1, le=60)
    sweep_param: Optional[str] = "price"
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    steps: int = Field(default=15, ge=3, le=41)
    swing_pct: float = Field(default=0.20, ge=0.05, le=0.50)
    target_metric: str = "total_net_profit"
    thresholds: Optional[Dict[str, float]] = None


@router.post("/scenarios/{scenario_id}/runs", status_code=201)
def create_run(
    scenario_id: str,
    payload: RunCreateRequest,
    request: Request,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("run:create")
    rate_limiter.check(f"run:{ctx.org_id}", max_requests=60, window_seconds=60)

    # Idempotency check
    if idempotency_key:
        existing = (
            db.query(SimulationRun)
            .filter(SimulationRun.organization_id == ctx.org_id, SimulationRun.idempotency_key == idempotency_key)
            .first()
        )
        if existing:
            return {"id": existing.id, "status": existing.status, "idempotent_replay": True, "metrics_summary": existing.metrics_summary_json}

    s = db.query(Scenario).filter(Scenario.id == scenario_id, Scenario.organization_id == ctx.org_id).first()
    if not s:
        raise api_error(404, "SCENARIO_NOT_FOUND", "Scenario not found.")
    mv = db.query(ModelVersion).filter(ModelVersion.id == s.model_version_id, ModelVersion.organization_id == ctx.org_id).first()
    if not mv:
        raise api_error(404, "MODEL_VERSION_NOT_FOUND", "Model version missing.")

    # Quota enforcement server-side
    sub = db.query(Subscription).filter(Subscription.organization_id == ctx.org_id).first()
    plan_cfg = PLAN_LIMITS.get(sub.plan if sub else "starter", PLAN_LIMITS["starter"])
    if payload.run_type == "monte_carlo" and payload.iterations > plan_cfg["max_mc_iterations"]:
        raise api_error(
            403,
            "QUOTA_EXCEEDED",
            f"Plan '{plan_cfg['label']}' allows up to {plan_cfg['max_mc_iterations']:,} Monte Carlo iterations.",
        )

    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    monthly_runs = (
        db.query(func.count(SimulationRun.id))
        .filter(SimulationRun.organization_id == ctx.org_id, SimulationRun.created_at >= month_start)
        .scalar()
        or 0
    )
    if monthly_runs >= plan_cfg["max_runs_per_month"]:
        raise api_error(403, "QUOTA_EXCEEDED", f"Monthly run limit ({plan_cfg['max_runs_per_month']}) reached for your plan.")

    resolved = _resolve_params(db, mv, s.parameter_overrides_json or {})
    snap = ScenarioSnapshot(
        organization_id=ctx.org_id,
        scenario_id=s.id,
        model_version_id=mv.id,
        dataset_version_id=s.dataset_version_id,
        scenario_name=s.name,
        scenario_type=s.scenario_type,
        resolved_params_json=resolved,
        parameter_overrides_json=s.parameter_overrides_json or {},
        distributions_json=s.distributions_json or {},
        correlations_json=s.correlations_json or [],
        constraints_json=s.constraints_json or {},
        events_json=s.events_json or [],
        engine_version=ENGINE_VERSION,
        random_seed=payload.random_seed,
        created_by_user_id=ctx.user.id,
    )
    db.add(snap)
    db.flush()

    eff_iters = payload.iterations if payload.run_type == "monte_carlo" else 1
    est_units = round(max(1.0, eff_iters / 250.0), 2)
    run = SimulationRun(
        organization_id=ctx.org_id,
        project_id=s.project_id,
        model_version_id=mv.id,
        scenario_id=s.id,
        scenario_snapshot_id=snap.id,
        dataset_version_id=s.dataset_version_id,
        run_type=payload.run_type,
        status="QUEUED",
        iterations=eff_iters,
        random_seed=payload.random_seed,
        engine_version=ENGINE_VERSION,
        idempotency_key=idempotency_key,
        config_json={
            "horizon_months": payload.horizon_months,
            "sweep_param": payload.sweep_param,
            "min_value": payload.min_value,
            "max_value": payload.max_value,
            "steps": payload.steps,
            "swing_pct": payload.swing_pct,
            "target_metric": payload.target_metric,
            "thresholds": payload.thresholds,
        },
        estimated_compute_units=est_units,
        created_by_user_id=ctx.user.id,
    )
    db.add(run)
    db.flush()
    db.add(
        UsageRecord(
            organization_id=ctx.org_id,
            category="run",
            quantity=1.0,
            metadata_json={"run_id": run.id, "run_type": run.run_type},
        )
    )
    db.add(
        UsageRecord(
            organization_id=ctx.org_id,
            category="compute_units",
            quantity=est_units,
            metadata_json={"run_id": run.id},
        )
    )
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="run.created",
        entity_type="simulation_run",
        entity_id=run.id,
        actor=ctx.user,
        metadata={"scenario": s.name, "run_type": run.run_type, "iterations": eff_iters, "seed": payload.random_seed},
        request=request,
    )
    db.commit()

    dispatch_mode = enqueue_simulation_run(run.id)
    db.refresh(run)
    return {
        "id": run.id,
        "status": run.status,
        "run_type": run.run_type,
        "iterations": run.iterations,
        "random_seed": run.random_seed,
        "estimated_compute_units": run.estimated_compute_units,
        "dispatch_mode": dispatch_mode,
        "metrics_summary": run.metrics_summary_json or {},
        "error_message": run.error_message,
        "created_at": run.created_at.isoformat(),
    }


@router.get("/runs")
def list_runs(
    project_id: Optional[str] = None,
    scenario_id: Optional[str] = None,
    limit: int = 50,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("run:read")
    q = db.query(SimulationRun, ScenarioSnapshot).join(
        ScenarioSnapshot, ScenarioSnapshot.id == SimulationRun.scenario_snapshot_id
    ).filter(SimulationRun.organization_id == ctx.org_id)
    if project_id:
        q = q.filter(SimulationRun.project_id == project_id)
    if scenario_id:
        q = q.filter(SimulationRun.scenario_id == scenario_id)
    rows = q.order_by(SimulationRun.created_at.desc()).limit(min(200, max(1, limit))).all()
    return {
        "runs": [
            {
                "id": r.id,
                "project_id": r.project_id,
                "scenario_id": r.scenario_id,
                "scenario_name": snap.scenario_name,
                "scenario_type": snap.scenario_type,
                "model_version_id": r.model_version_id,
                "run_type": r.run_type,
                "status": r.status,
                "progress_pct": r.progress_pct,
                "iterations": r.iterations,
                "random_seed": r.random_seed,
                "engine_version": r.engine_version,
                "metrics_summary": r.metrics_summary_json or {},
                "estimated_compute_units": r.estimated_compute_units,
                "error_code": r.error_code,
                "error_message": r.error_message,
                "created_at": r.created_at.isoformat(),
                "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            }
            for r, snap in rows
        ]
    }


@router.get("/runs/{run_id}")
def get_run(run_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("run:read")
    run = db.query(SimulationRun).filter(SimulationRun.id == run_id, SimulationRun.organization_id == ctx.org_id).first()
    if not run:
        raise api_error(404, "RUN_NOT_FOUND", "Simulation run not found.")
    snap = db.query(ScenarioSnapshot).filter(ScenarioSnapshot.id == run.scenario_snapshot_id).first()
    return {
        "id": run.id,
        "project_id": run.project_id,
        "scenario_id": run.scenario_id,
        "scenario_name": snap.scenario_name if snap else "",
        "scenario_type": snap.scenario_type if snap else "",
        "model_version_id": run.model_version_id,
        "dataset_version_id": run.dataset_version_id,
        "run_type": run.run_type,
        "status": run.status,
        "progress_pct": run.progress_pct,
        "iterations": run.iterations,
        "random_seed": run.random_seed,
        "engine_version": run.engine_version,
        "metrics_summary": run.metrics_summary_json or {},
        "logs": run.logs_json or [],
        "error_code": run.error_code,
        "error_message": run.error_message,
        "resolved_params": snap.resolved_params_json if snap else {},
        "created_at": run.created_at.isoformat(),
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str, request: Request, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("run:cancel")
    run = db.query(SimulationRun).filter(SimulationRun.id == run_id, SimulationRun.organization_id == ctx.org_id).first()
    if not run:
        raise api_error(404, "RUN_NOT_FOUND", "Simulation run not found.")
    if run.status in ("SUCCEEDED", "FAILED", "CANCELLED"):
        return {"id": run.id, "status": run.status}
    run.cancel_requested = True
    if run.status in ("CREATED", "QUEUED"):
        run.status = "CANCELLED"
        run.finished_at = datetime.now(timezone.utc)
    else:
        run.status = "CANCEL_REQUESTED"
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="run.cancelled",
        entity_type="simulation_run",
        entity_id=run.id,
        actor=ctx.user,
        request=request,
    )
    db.commit()
    return {"id": run.id, "status": run.status}


@router.get("/runs/{run_id}/results")
def get_run_results(run_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("run:read")
    run = db.query(SimulationRun).filter(SimulationRun.id == run_id, SimulationRun.organization_id == ctx.org_id).first()
    if not run:
        raise api_error(404, "RUN_NOT_FOUND", "Simulation run not found.")
    if run.status != "SUCCEEDED" or not run.result_artifact_key:
        raise api_error(409, "RESULTS_NOT_READY", f"Run status is '{run.status}'.")
    if not storage.verify_key_belongs_to_org(run.result_artifact_key, ctx.org_id):
        raise api_error(403, "CROSS_ORG_ACCESS_DENIED", "Artifact ownership verification failed.")
    raw = storage.get_bytes(run.result_artifact_key)
    data = json.loads(raw.decode("utf-8"))
    snap = db.query(ScenarioSnapshot).filter(ScenarioSnapshot.id == run.scenario_snapshot_id).first()
    metrics_db = db.query(SimulationMetric).filter(SimulationMetric.run_id == run.id).all()
    mv = db.query(ModelVersion).filter(ModelVersion.id == run.model_version_id).first()
    return {
        "run": {
            "id": run.id,
            "project_id": run.project_id,
            "scenario_id": run.scenario_id,
            "scenario_name": snap.scenario_name if snap else "",
            "scenario_type": snap.scenario_type if snap else "",
            "model_version_id": run.model_version_id,
            "dataset_version_id": run.dataset_version_id,
            "run_type": run.run_type,
            "iterations": run.iterations,
            "random_seed": run.random_seed,
            "engine_version": run.engine_version,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        },
        "limitations": mv.limitations_json if mv else [],
        "metrics": [
            {
                "metric_key": m.metric_key,
                "label": m.label,
                "unit": m.unit,
                "value": m.value,
                "p10": m.p10,
                "p50": m.p50,
                "p90": m.p90,
                "std": m.std,
                "breach_probability": m.breach_probability,
            }
            for m in metrics_db
        ],
        "data": data,
    }


@router.post("/runs/{run_id}/explanations")
def explain_run_delta(run_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("run:read")
    run = db.query(SimulationRun).filter(SimulationRun.id == run_id, SimulationRun.organization_id == ctx.org_id).first()
    if not run:
        raise api_error(404, "RUN_NOT_FOUND", "Simulation run not found.")
    snap = db.query(ScenarioSnapshot).filter(ScenarioSnapshot.id == run.scenario_snapshot_id).first()
    base_scen = (
        db.query(Scenario)
        .filter(Scenario.organization_id == ctx.org_id, Scenario.project_id == run.project_id, Scenario.is_baseline.is_(True))
        .first()
    )
    base_params = dict(snap.resolved_params_json) if snap else {}
    if base_scen and snap and base_scen.id != snap.scenario_id:
        base_snap = (
            db.query(ScenarioSnapshot)
            .filter(ScenarioSnapshot.scenario_id == base_scen.id)
            .order_by(ScenarioSnapshot.created_at.desc())
            .first()
        )
        if base_snap:
            base_params = dict(base_snap.resolved_params_json)
        else:
            mv = db.query(ModelVersion).filter(ModelVersion.id == base_scen.model_version_id).first()
            if mv:
                base_params = _resolve_params(db, mv, base_scen.parameter_overrides_json or {})

    exp = explain_scenario_delta(
        base_params,
        snap.resolved_params_json if snap else {},
        horizon_months=int((run.config_json or {}).get("horizon_months", 12)),
        constraints=snap.constraints_json if snap else None,
    )
    return {"run_id": run.id, "scenario_name": snap.scenario_name if snap else "", "explanation": exp}


@router.get("/projects/{project_id}/comparison")
def get_project_comparison(project_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("run:read")
    proj = _verify_project(db, ctx.org_id, project_id)
    scenarios = (
        db.query(Scenario)
        .filter(Scenario.organization_id == ctx.org_id, Scenario.project_id == proj.id)
        .order_by(Scenario.is_baseline.desc(), Scenario.created_at.asc())
        .all()
    )
    baseline_summary = None
    cards = []
    for s in scenarios:
        det_run = (
            db.query(SimulationRun)
            .filter(SimulationRun.scenario_id == s.id, SimulationRun.run_type == "deterministic", SimulationRun.status == "SUCCEEDED")
            .order_by(SimulationRun.created_at.desc())
            .first()
        )
        mc_run = (
            db.query(SimulationRun)
            .filter(SimulationRun.scenario_id == s.id, SimulationRun.run_type == "monte_carlo", SimulationRun.status == "SUCCEEDED")
            .order_by(SimulationRun.created_at.desc())
            .first()
        )
        det_data = json.loads(storage.get_bytes(det_run.result_artifact_key).decode("utf-8")) if (det_run and det_run.result_artifact_key and storage.exists(det_run.result_artifact_key)) else None
        mc_data = json.loads(storage.get_bytes(mc_run.result_artifact_key).decode("utf-8")) if (mc_run and mc_run.result_artifact_key and storage.exists(mc_run.result_artifact_key)) else None

        summary = det_data["summary"] if det_data else None
        if s.is_baseline and summary:
            baseline_summary = summary

        cards.append(
            {
                "scenario_id": s.id,
                "name": s.name,
                "description": s.description,
                "scenario_type": s.scenario_type,
                "is_baseline": s.is_baseline,
                "overrides": s.parameter_overrides_json or {},
                "det_run_id": det_run.id if det_run else None,
                "mc_run_id": mc_run.id if mc_run else None,
                "summary": summary,
                "monthly_series": det_data.get("monthly_series", []) if det_data else [],
                "monte_carlo": {
                    "run_id": mc_run.id,
                    "iterations": mc_run.iterations,
                    "random_seed": mc_run.random_seed,
                    "metrics": mc_data.get("metrics"),
                    "monthly_bands": mc_data.get("monthly_bands", []),
                    "histograms": mc_data.get("histograms", {}),
                    "risk_drivers": mc_data.get("risk_drivers", []),
                }
                if mc_run and mc_data
                else None,
            }
        )

    # Compute delta vs baseline
    if baseline_summary:
        for c in cards:
            if c["summary"]:
                c["deltas_vs_baseline"] = {
                    "total_revenue": round(c["summary"]["total_revenue"] - baseline_summary["total_revenue"], 2),
                    "total_net_profit": round(c["summary"]["total_net_profit"] - baseline_summary["total_net_profit"], 2),
                    "ending_customers": round(c["summary"]["ending_customers"] - baseline_summary["ending_customers"], 2),
                    "ending_cash": round(c["summary"]["ending_cash"] - baseline_summary["ending_cash"], 2),
                }

    sens_run = (
        db.query(SimulationRun)
        .filter(SimulationRun.project_id == proj.id, SimulationRun.run_type == "sensitivity", SimulationRun.status == "SUCCEEDED")
        .order_by(SimulationRun.created_at.desc())
        .first()
    )
    sweep_run = (
        db.query(SimulationRun)
        .filter(SimulationRun.project_id == proj.id, SimulationRun.run_type == "sweep", SimulationRun.status == "SUCCEEDED")
        .order_by(SimulationRun.created_at.desc())
        .first()
    )
    sens_data = json.loads(storage.get_bytes(sens_run.result_artifact_key).decode("utf-8")) if (sens_run and sens_run.result_artifact_key and storage.exists(sens_run.result_artifact_key)) else None
    sweep_data = json.loads(storage.get_bytes(sweep_run.result_artifact_key).decode("utf-8")) if (sweep_run and sweep_run.result_artifact_key and storage.exists(sweep_run.result_artifact_key)) else None

    return {
        "project_id": proj.id,
        "project_name": proj.name,
        "currency": proj.currency,
        "is_synthetic_demo": proj.is_synthetic_demo,
        "scenarios": cards,
        "sensitivity": sens_data,
        "sweep": sweep_data,
    }


# ---------------------------------------------------------------------------
# Reports & Shareable Links
# ---------------------------------------------------------------------------
@router.get("/runs/{run_id}/export/{fmt}")
def export_run_report(
    run_id: str,
    fmt: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("report:export")
    rate_limiter.check(f"export:{ctx.org_id}", max_requests=30, window_seconds=300)
    if fmt not in ("csv", "pdf"):
        raise api_error(400, "UNSUPPORTED_FORMAT", "Only 'csv' and 'pdf' exports are supported.")

    run = db.query(SimulationRun).filter(SimulationRun.id == run_id, SimulationRun.organization_id == ctx.org_id).first()
    if not run or run.status != "SUCCEEDED" or not run.result_artifact_key:
        raise api_error(404, "RUN_NOT_READY", "Completed simulation run not found.")

    proj = db.query(Project).filter(Project.id == run.project_id).first()
    snap = db.query(ScenarioSnapshot).filter(ScenarioSnapshot.id == run.scenario_snapshot_id).first()
    mv = db.query(ModelVersion).filter(ModelVersion.id == run.model_version_id).first()
    result_data = json.loads(storage.get_bytes(run.result_artifact_key).decode("utf-8"))

    run_meta = {
        "id": run.id,
        "scenario_name": snap.scenario_name if snap else "",
        "run_type": run.run_type,
        "iterations": run.iterations,
        "random_seed": run.random_seed,
        "model_version_id": run.model_version_id,
        "dataset_version_id": run.dataset_version_id,
        "engine_version": run.engine_version,
        "resolved_params": snap.resolved_params_json if snap else {},
    }

    if fmt == "csv":
        data = generate_run_csv_report(run_meta, result_data)
        media_type = "text/csv; charset=utf-8"
        filename = f"futurescape-run-{run.id[:8]}.csv"
        art_type = "report_csv"
    else:
        exp_text = ""
        base_scen = (
            db.query(Scenario)
            .filter(Scenario.organization_id == ctx.org_id, Scenario.project_id == run.project_id, Scenario.is_baseline.is_(True))
            .first()
        )
        if base_scen and snap and base_scen.id != snap.scenario_id:
            bs = db.query(ScenarioSnapshot).filter(ScenarioSnapshot.scenario_id == base_scen.id).order_by(ScenarioSnapshot.created_at.desc()).first()
            if bs:
                exp_text = explain_scenario_delta(bs.resolved_params_json, snap.resolved_params_json, int((run.config_json or {}).get("horizon_months", 12)))["narrative"]
        data = generate_decision_brief_pdf(
            {"name": proj.name if proj else "", "decision_statement": proj.decision_statement if proj else "", "currency": proj.currency if proj else "USD", "is_synthetic_demo": proj.is_synthetic_demo if proj else False},
            run_meta,
            result_data,
            mv.limitations_json if mv else [],
            explanation_text=exp_text,
        )
        media_type = "application/pdf"
        filename = f"futurescape-decision-brief-{run.id[:8]}.pdf"
        art_type = "report_pdf"

    key = storage.put_bytes(ctx.org_id, "exports", fmt, data)
    db.add(
        SimulationArtifact(
            organization_id=ctx.org_id,
            project_id=run.project_id,
            run_id=run.id,
            artifact_type=art_type,
            filename=filename,
            storage_key=key,
            created_by_user_id=ctx.user.id,
        )
    )
    db.add(UsageRecord(organization_id=ctx.org_id, category="export", quantity=1.0, metadata_json={"format": fmt}))
    record_audit(
        db,
        organization_id=ctx.org_id,
        action=f"report.exported_{fmt}",
        entity_type="simulation_run",
        entity_id=run.id,
        actor=ctx.user,
        metadata={"filename": filename, "bytes": len(data)},
        request=request,
    )
    db.commit()
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports")
def list_reports(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("report:read")
    arts = (
        db.query(SimulationArtifact)
        .filter(SimulationArtifact.organization_id == ctx.org_id)
        .order_by(SimulationArtifact.created_at.desc())
        .limit(100)
        .all()
    )
    return {
        "artifacts": [
            {
                "id": a.id,
                "project_id": a.project_id,
                "run_id": a.run_id,
                "artifact_type": a.artifact_type,
                "filename": a.filename,
                "has_share_link": bool(a.share_token_hash),
                "share_revoked": a.share_revoked,
                "share_expires_at": a.share_expires_at.isoformat() if a.share_expires_at else None,
                "created_at": a.created_at.isoformat(),
            }
            for a in arts
        ]
    }


@router.post("/artifacts/{artifact_id}/share")
def create_share_link(
    artifact_id: str,
    request: Request,
    expires_hours: int = 72,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("report:share")
    art = db.query(SimulationArtifact).filter(SimulationArtifact.id == artifact_id, SimulationArtifact.organization_id == ctx.org_id).first()
    if not art:
        raise api_error(404, "ARTIFACT_NOT_FOUND", "Report artifact not found.")
    tok = generate_opaque_token("shr")
    art.share_token_hash = sha256_hex(tok)
    art.share_expires_at = datetime.now(timezone.utc) + timedelta(hours=max(1, min(720, expires_hours)))
    art.share_revoked = False
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="report.share_created",
        entity_type="simulation_artifact",
        entity_id=art.id,
        actor=ctx.user,
        metadata={"expires_hours": expires_hours},
        request=request,
    )
    db.commit()
    return {"share_token": tok, "expires_at": art.share_expires_at.isoformat(), "artifact_id": art.id}


@router.post("/artifacts/{artifact_id}/revoke-share")
def revoke_share_link(
    artifact_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("report:share")
    art = db.query(SimulationArtifact).filter(SimulationArtifact.id == artifact_id, SimulationArtifact.organization_id == ctx.org_id).first()
    if not art:
        raise api_error(404, "ARTIFACT_NOT_FOUND", "Report artifact not found.")
    art.share_revoked = True
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="report.share_revoked",
        entity_type="simulation_artifact",
        entity_id=art.id,
        actor=ctx.user,
        request=request,
    )
    db.commit()
    return {"artifact_id": art.id, "share_revoked": True}


# ---------------------------------------------------------------------------
# AI Decision Copilot
# ---------------------------------------------------------------------------
class CopilotQueryRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=2000)
    requested_tool: Optional[str] = None
    run_id: Optional[str] = None
    model_version_id: Optional[str] = None
    dataset_id: Optional[str] = None


@router.post("/projects/{project_id}/copilot")
def copilot_query(
    project_id: str,
    payload: CopilotQueryRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("copilot:use")
    rate_limiter.check(f"copilot:{ctx.org_id}", max_requests=40, window_seconds=60)
    proj = _verify_project(db, ctx.org_id, project_id)
    res = execute_copilot_request(
        db,
        org=ctx.organization,
        user=ctx.user,
        project=proj,
        prompt=payload.prompt,
        requested_tool=payload.requested_tool,
        run_id=payload.run_id,
        model_version_id=payload.model_version_id,
        dataset_id=payload.dataset_id,
    )
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="copilot.invoked",
        entity_type="project",
        entity_id=proj.id,
        actor=ctx.user,
        metadata={"tool": res.get("tool_used"), "injection_detected": res.get("injection_detected"), "provider": res.get("provider")},
        request=request,
    )
    db.commit()
    return res


@router.get("/copilot/logs")
def list_copilot_logs(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("audit:read")
    logs = (
        db.query(CopilotLog)
        .filter(CopilotLog.organization_id == ctx.org_id)
        .order_by(CopilotLog.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "logs": [
            {
                "id": l.id,
                "provider": l.provider,
                "model_name": l.model_name,
                "prompt_template_version": l.prompt_template_version,
                "tool_calls": l.tool_calls_json,
                "redacted_pii_count": l.redacted_pii_count,
                "injection_detected": l.injection_detected,
                "status": l.status,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }
