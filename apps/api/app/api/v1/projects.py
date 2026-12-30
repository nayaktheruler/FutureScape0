from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, record_audit
from app.core.errors import api_error
from app.core.rbac import PLAN_LIMITS
from app.engine.model_templates import get_template
from app.engine.simulator import ENGINE_VERSION, compare_actuals_and_calibrate
from app.engine.validator import validate_model_spec
from app.models.entities import (
    ActualRecord,
    Approval,
    Comment,
    Dataset,
    ModelEdge,
    ModelVariable,
    ModelVersion,
    Project,
    Scenario,
    SimulationModel,
    SimulationRun,
    Subscription,
    User,
)


router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = ""
    decision_statement: str = ""
    business_unit: str = "Core Business"
    stakeholders: List[str] = Field(default_factory=list)
    decision_deadline: Optional[str] = None
    planning_horizon_months: int = Field(default=12, ge=1, le=60)
    currency: Optional[str] = None
    success_metrics: List[str] = Field(default_factory=list)
    risk_tolerance: str = "moderate"
    confidentiality: str = "internal"
    template_key: Optional[str] = "sme_pricing_growth"


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = None
    decision_statement: Optional[str] = None
    business_unit: Optional[str] = None
    decision_deadline: Optional[str] = None
    planning_horizon_months: Optional[int] = Field(default=None, ge=1, le=60)
    risk_tolerance: Optional[str] = None
    confidentiality: Optional[str] = None
    status: Optional[str] = None


class CommentCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    target_type: str = "project"
    target_id: Optional[str] = None


class ApprovalCreateRequest(BaseModel):
    target_type: str = "project"
    target_id: Optional[str] = None
    decision: str = Field(pattern="^(approved|rejected|requested_changes)$")
    rationale: str = Field(default="", max_length=2000)


class ActualRecordRequest(BaseModel):
    month_index: int = Field(ge=1, le=120)
    period_label: str = ""
    actual_revenue: float
    actual_net_profit: float
    actual_customers: float = Field(ge=0)
    actual_churn_rate: Optional[float] = Field(default=None, ge=0, le=1)
    notes: str = ""


def _serialize_project(db: Session, p: Project) -> Dict[str, Any]:
    ds_cnt = db.query(func.count(Dataset.id)).filter(Dataset.project_id == p.id).scalar() or 0
    mdl_cnt = db.query(func.count(SimulationModel.id)).filter(SimulationModel.project_id == p.id).scalar() or 0
    scn_cnt = db.query(func.count(Scenario.id)).filter(Scenario.project_id == p.id).scalar() or 0
    run_cnt = db.query(func.count(SimulationRun.id)).filter(SimulationRun.project_id == p.id).scalar() or 0
    return {
        "id": p.id,
        "organization_id": p.organization_id,
        "name": p.name,
        "description": p.description,
        "decision_statement": p.decision_statement,
        "business_unit": p.business_unit,
        "owner_user_id": p.owner_user_id,
        "stakeholders": p.stakeholders_json or [],
        "decision_deadline": p.decision_deadline,
        "planning_horizon_months": p.planning_horizon_months,
        "currency": p.currency,
        "success_metrics": p.success_metrics_json or [],
        "risk_tolerance": p.risk_tolerance,
        "confidentiality": p.confidentiality,
        "status": p.status,
        "is_synthetic_demo": p.is_synthetic_demo,
        "counts": {"datasets": ds_cnt, "models": mdl_cnt, "scenarios": scn_cnt, "runs": run_cnt},
        "created_at": p.created_at.isoformat(),
        "updated_at": p.updated_at.isoformat(),
    }


def _get_org_project(db: Session, org_id: str, project_id: str) -> Project:
    proj = db.query(Project).filter(Project.id == project_id, Project.organization_id == org_id).first()
    if not proj:
        raise api_error(404, "PROJECT_NOT_FOUND", "Project not found in your organization.")
    return proj


@router.get("")
def list_projects(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    projects = (
        db.query(Project)
        .filter(Project.organization_id == ctx.org_id)
        .order_by(Project.updated_at.desc())
        .all()
    )
    if not projects:
        return {"projects": []}
    # Batch aggregate counts (avoids 4*N query overhead on large workspaces)
    p_ids = [p.id for p in projects]
    ds_map = dict(
        db.query(Dataset.project_id, func.count(Dataset.id))
        .filter(Dataset.project_id.in_(p_ids))
        .group_by(Dataset.project_id)
        .all()
    )
    mdl_map = dict(
        db.query(SimulationModel.project_id, func.count(SimulationModel.id))
        .filter(SimulationModel.project_id.in_(p_ids))
        .group_by(SimulationModel.project_id)
        .all()
    )
    scn_map = dict(
        db.query(Scenario.project_id, func.count(Scenario.id))
        .filter(Scenario.project_id.in_(p_ids))
        .group_by(Scenario.project_id)
        .all()
    )
    run_map = dict(
        db.query(SimulationRun.project_id, func.count(SimulationRun.id))
        .filter(SimulationRun.project_id.in_(p_ids))
        .group_by(SimulationRun.project_id)
        .all()
    )
    out = []
    for p in projects:
        out.append(
            {
                "id": p.id,
                "organization_id": p.organization_id,
                "name": p.name,
                "description": p.description,
                "decision_statement": p.decision_statement,
                "business_unit": p.business_unit,
                "owner_user_id": p.owner_user_id,
                "stakeholders": p.stakeholders_json or [],
                "decision_deadline": p.decision_deadline,
                "planning_horizon_months": p.planning_horizon_months,
                "currency": p.currency,
                "success_metrics": p.success_metrics_json or [],
                "risk_tolerance": p.risk_tolerance,
                "confidentiality": p.confidentiality,
                "status": p.status,
                "is_synthetic_demo": p.is_synthetic_demo,
                "counts": {
                    "datasets": ds_map.get(p.id, 0),
                    "models": mdl_map.get(p.id, 0),
                    "scenarios": scn_map.get(p.id, 0),
                    "runs": run_map.get(p.id, 0),
                },
                "created_at": p.created_at.isoformat(),
                "updated_at": p.updated_at.isoformat(),
            }
        )
    return {"projects": out}


@router.post("", status_code=201)
def create_project(
    payload: ProjectCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("project:write")
    sub = db.query(Subscription).filter(Subscription.organization_id == ctx.org_id).first()
    plan_cfg = PLAN_LIMITS.get(sub.plan if sub else "starter", PLAN_LIMITS["starter"])
    cur_count = db.query(func.count(Project.id)).filter(Project.organization_id == ctx.org_id).scalar() or 0
    if cur_count >= plan_cfg["max_projects"]:
        raise api_error(403, "QUOTA_EXCEEDED", f"Plan '{plan_cfg['label']}' allows up to {plan_cfg['max_projects']} projects.")

    p = Project(
        organization_id=ctx.org_id,
        name=payload.name.strip(),
        description=payload.description,
        decision_statement=payload.decision_statement,
        business_unit=payload.business_unit,
        owner_user_id=ctx.user.id,
        stakeholders_json=payload.stakeholders,
        decision_deadline=payload.decision_deadline,
        planning_horizon_months=payload.planning_horizon_months,
        currency=(payload.currency or ctx.organization.currency).upper()[:10],
        success_metrics_json=payload.success_metrics,
        risk_tolerance=payload.risk_tolerance,
        confidentiality=payload.confidentiality,
        status="draft",
        is_synthetic_demo=ctx.organization.is_demo,
    )
    db.add(p)
    db.flush()

    # Bootstrap selected model template so the project immediately has an editable draft model
    if payload.template_key:
        tpl = get_template(payload.template_key)
        model = SimulationModel(
            organization_id=ctx.org_id,
            project_id=p.id,
            name=tpl["name"],
            description=tpl["description"],
            template_key=tpl["template_key"],
            domain=tpl["domain"],
            created_by_user_id=ctx.user.id,
        )
        db.add(model)
        db.flush()
        val_report = validate_model_spec(tpl["variables"], tpl["edges"], p.planning_horizon_months)
        mv = ModelVersion(
            organization_id=ctx.org_id,
            model_id=model.id,
            version_number=1,
            status="draft",
            notes="Initialized from template; review and approve assumptions before running.",
            engine_version=ENGINE_VERSION,
            horizon_months=p.planning_horizon_months,
            validation_report_json=val_report,
            limitations_json=tpl["limitations"],
            assumptions_approved=False,
            created_by_user_id=ctx.user.id,
        )
        db.add(mv)
        db.flush()
        model.active_version_id = mv.id
        for v in tpl["variables"]:
            db.add(
                ModelVariable(
                    organization_id=ctx.org_id,
                    model_version_id=mv.id,
                    variable_key=v["variable_key"],
                    name=v["name"],
                    description=v.get("description", ""),
                    kind=v["kind"],
                    unit=v.get("unit", ""),
                    source=v.get("source", "assumption"),
                    default_value=v.get("default_value"),
                    min_value=v.get("min_value"),
                    max_value=v.get("max_value"),
                    confidence=v.get("confidence", "medium"),
                    formula=v.get("formula"),
                    position_x=v.get("position_x", 0),
                    position_y=v.get("position_y", 0),
                )
            )
        for e in tpl["edges"]:
            db.add(
                ModelEdge(
                    organization_id=ctx.org_id,
                    model_version_id=mv.id,
                    source_key=e["source_key"],
                    target_key=e["target_key"],
                    label=e.get("label", ""),
                )
            )
        # Create default Baseline scenario
        db.add(
            Scenario(
                organization_id=ctx.org_id,
                project_id=p.id,
                model_version_id=mv.id,
                name="Baseline (Current Plan)",
                description="Default reference scenario using approved model parameters.",
                scenario_type="baseline",
                is_baseline=True,
                created_by_user_id=ctx.user.id,
            )
        )

    record_audit(
        db,
        organization_id=ctx.org_id,
        action="project.created",
        entity_type="project",
        entity_id=p.id,
        actor=ctx.user,
        metadata={"name": p.name, "template_key": payload.template_key},
        request=request,
    )
    db.commit()
    return _serialize_project(db, p)


@router.get("/{project_id}")
def get_project(project_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    p = _get_org_project(db, ctx.org_id, project_id)
    return _serialize_project(db, p)


@router.patch("/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("project:write")
    p = _get_org_project(db, ctx.org_id, project_id)
    for field in ("name", "description", "decision_statement", "business_unit", "decision_deadline", "planning_horizon_months", "risk_tolerance", "confidentiality", "status"):
        val = getattr(payload, field)
        if val is not None:
            setattr(p, field, val)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="project.updated",
        entity_type="project",
        entity_id=p.id,
        actor=ctx.user,
        metadata={"status": p.status},
        request=request,
    )
    db.commit()
    return _serialize_project(db, p)


@router.delete("/{project_id}")
def delete_project(
    project_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("project:delete")
    p = _get_org_project(db, ctx.org_id, project_id)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="project.deleted",
        entity_type="project",
        entity_id=p.id,
        actor=ctx.user,
        metadata={"name": p.name},
        request=request,
    )
    db.delete(p)
    db.commit()
    return {"deleted": True}


@router.get("/{project_id}/comments")
def list_comments(project_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    _get_org_project(db, ctx.org_id, project_id)
    rows = (
        db.query(Comment, User)
        .outerjoin(User, User.id == Comment.author_user_id)
        .filter(Comment.organization_id == ctx.org_id, Comment.project_id == project_id)
        .order_by(Comment.created_at.desc())
        .all()
    )
    return {
        "comments": [
            {
                "id": c.id,
                "target_type": c.target_type,
                "target_id": c.target_id,
                "body": c.body,
                "mentions": c.mentions_json or [],
                "author_name": u.full_name if u else "Deleted user",
                "author_email": u.email if u else "",
                "created_at": c.created_at.isoformat(),
            }
            for c, u in rows
        ]
    }


@router.post("/{project_id}/comments", status_code=201)
def create_comment(
    project_id: str,
    payload: CommentCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("comment:write")
    _get_org_project(db, ctx.org_id, project_id)
    mentions = re.findall(r"@([a-zA-Z0-9_.-]+)", payload.body)
    c = Comment(
        organization_id=ctx.org_id,
        project_id=project_id,
        target_type=payload.target_type,
        target_id=payload.target_id or project_id,
        body=payload.body.strip(),
        mentions_json=mentions,
        author_user_id=ctx.user.id,
    )
    db.add(c)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="comment.created",
        entity_type="comment",
        entity_id=c.id,
        actor=ctx.user,
        metadata={"project_id": project_id, "mentions": mentions},
        request=request,
    )
    db.commit()
    return {"id": c.id, "body": c.body, "mentions": mentions, "created_at": c.created_at.isoformat()}


@router.get("/{project_id}/approvals")
def list_approvals(project_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    _get_org_project(db, ctx.org_id, project_id)
    rows = (
        db.query(Approval, User)
        .outerjoin(User, User.id == Approval.decided_by_user_id)
        .filter(Approval.organization_id == ctx.org_id, Approval.project_id == project_id)
        .order_by(Approval.decided_at.desc())
        .all()
    )
    return {
        "approvals": [
            {
                "id": a.id,
                "target_type": a.target_type,
                "target_id": a.target_id,
                "decision": a.decision,
                "rationale": a.rationale,
                "decided_by_name": u.full_name if u else "Unknown",
                "decided_by_email": u.email if u else "",
                "decided_at": a.decided_at.isoformat(),
            }
            for a, u in rows
        ]
    }


@router.post("/{project_id}/approvals", status_code=201)
def create_approval(
    project_id: str,
    payload: ApprovalCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("approval:decide")
    p = _get_org_project(db, ctx.org_id, project_id)
    a = Approval(
        organization_id=ctx.org_id,
        project_id=project_id,
        target_type=payload.target_type,
        target_id=payload.target_id or project_id,
        decision=payload.decision,
        rationale=payload.rationale,
        decided_by_user_id=ctx.user.id,
    )
    db.add(a)
    if payload.target_type == "project":
        p.status = "approved" if payload.decision == "approved" else "in_review"
    record_audit(
        db,
        organization_id=ctx.org_id,
        action=f"approval.{payload.decision}",
        entity_type="approval",
        entity_id=a.id,
        actor=ctx.user,
        metadata={"project_id": project_id, "target_type": payload.target_type, "rationale": payload.rationale},
        request=request,
    )
    db.commit()
    return {"id": a.id, "decision": a.decision, "rationale": a.rationale, "decided_at": a.decided_at.isoformat()}


@router.get("/{project_id}/actuals")
def list_actuals(project_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    _get_org_project(db, ctx.org_id, project_id)
    records = (
        db.query(ActualRecord)
        .filter(ActualRecord.organization_id == ctx.org_id, ActualRecord.project_id == project_id)
        .order_by(ActualRecord.month_index.asc())
        .all()
    )
    # Compare against latest successful baseline deterministic run if present
    calibration = {"compared_months": 0, "drift_status": "insufficient_data", "rows": [], "recommendations": []}
    if records:
        import json
        from app.core.storage import storage

        base_run = (
            db.query(SimulationRun)
            .join(Scenario, Scenario.id == SimulationRun.scenario_id)
            .filter(
                SimulationRun.organization_id == ctx.org_id,
                SimulationRun.project_id == project_id,
                SimulationRun.status == "SUCCEEDED",
                SimulationRun.run_type == "deterministic",
                Scenario.is_baseline.is_(True),
            )
            .order_by(SimulationRun.created_at.desc())
            .first()
        )
        if base_run and base_run.result_artifact_key and storage.exists(base_run.result_artifact_key):
            res_data = json.loads(storage.get_bytes(base_run.result_artifact_key).decode("utf-8"))
            act_dicts = [
                {
                    "month_index": r.month_index,
                    "period_label": r.period_label,
                    "actual_revenue": r.actual_revenue,
                    "actual_net_profit": r.actual_net_profit,
                    "actual_customers": r.actual_customers,
                }
                for r in records
            ]
            calibration = compare_actuals_and_calibrate(res_data.get("monthly_series", []), act_dicts)

    return {
        "actuals": [
            {
                "id": r.id,
                "month_index": r.month_index,
                "period_label": r.period_label,
                "actual_revenue": r.actual_revenue,
                "actual_net_profit": r.actual_net_profit,
                "actual_customers": r.actual_customers,
                "actual_churn_rate": r.actual_churn_rate,
                "notes": r.notes,
            }
            for r in records
        ],
        "calibration": calibration,
    }


@router.post("/{project_id}/actuals", status_code=201)
def upsert_actual(
    project_id: str,
    payload: ActualRecordRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("scenario:write")
    _get_org_project(db, ctx.org_id, project_id)
    existing = (
        db.query(ActualRecord)
        .filter(ActualRecord.project_id == project_id, ActualRecord.month_index == payload.month_index)
        .first()
    )
    if existing:
        existing.period_label = payload.period_label or f"M{payload.month_index}"
        existing.actual_revenue = payload.actual_revenue
        existing.actual_net_profit = payload.actual_net_profit
        existing.actual_customers = payload.actual_customers
        existing.actual_churn_rate = payload.actual_churn_rate
        existing.notes = payload.notes
        rec = existing
    else:
        rec = ActualRecord(
            organization_id=ctx.org_id,
            project_id=project_id,
            month_index=payload.month_index,
            period_label=payload.period_label or f"M{payload.month_index}",
            actual_revenue=payload.actual_revenue,
            actual_net_profit=payload.actual_net_profit,
            actual_customers=payload.actual_customers,
            actual_churn_rate=payload.actual_churn_rate,
            notes=payload.notes,
        )
        db.add(rec)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="actual.recorded",
        entity_type="actual_record",
        entity_id=project_id,
        actor=ctx.user,
        metadata={"month_index": payload.month_index, "actual_revenue": payload.actual_revenue},
        request=request,
    )
    db.commit()
    return {"id": rec.id, "month_index": rec.month_index}
