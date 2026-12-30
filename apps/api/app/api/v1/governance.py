from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, record_audit
from app.core.errors import api_error
from app.core.metrics import metrics
from app.core.rate_limit import rate_limiter
from app.core.rbac import ALL_PERMISSIONS, PLAN_LIMITS
from app.core.security import generate_opaque_token, sha256_hex, validate_outbound_url
from app.services.connectivity import get_static_config_summary, run_all_connection_tests
from app.models.entities import (
    ApiKey,
    AuditEvent,
    Dataset,
    FeedbackItem,
    Integration,
    Notification,
    OrganizationMember,
    Project,
    Scenario,
    SimulationRun,
    Subscription,
    UsageRecord,
    WebhookEndpoint,
)
from app.services.reports import generate_audit_csv_export


router = APIRouter(tags=["governance"])


# ---------------------------------------------------------------------------
# Overview Dashboard Stats (100% live DB queries — zero hardcoded numbers)
# ---------------------------------------------------------------------------
@router.get("/overview")
def get_overview(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    org_id = ctx.org_id
    proj_cnt = db.query(func.count(Project.id)).filter(Project.organization_id == org_id).scalar() or 0
    ds_cnt = db.query(func.count(Dataset.id)).filter(Dataset.organization_id == org_id).scalar() or 0
    scn_cnt = db.query(func.count(Scenario.id)).filter(Scenario.organization_id == org_id).scalar() or 0
    run_cnt = db.query(func.count(SimulationRun.id)).filter(SimulationRun.organization_id == org_id).scalar() or 0
    succeeded_cnt = (
        db.query(func.count(SimulationRun.id))
        .filter(SimulationRun.organization_id == org_id, SimulationRun.status == "SUCCEEDED")
        .scalar()
        or 0
    )
    member_cnt = db.query(func.count(OrganizationMember.id)).filter(OrganizationMember.organization_id == org_id, OrganizationMember.is_active.is_(True)).scalar() or 0

    recent_projects = (
        db.query(Project)
        .filter(Project.organization_id == org_id)
        .order_by(Project.updated_at.desc())
        .limit(5)
        .all()
    )
    recent_runs = (
        db.query(SimulationRun)
        .filter(SimulationRun.organization_id == org_id)
        .order_by(SimulationRun.created_at.desc())
        .limit(6)
        .all()
    )
    recent_audit = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == org_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(6)
        .all()
    )
    return {
        "organization": {
            "id": ctx.organization.id,
            "name": ctx.organization.name,
            "currency": ctx.organization.currency,
            "is_demo": ctx.organization.is_demo,
            "my_role": ctx.role,
        },
        "kpis": {
            "projects": proj_cnt,
            "datasets": ds_cnt,
            "scenarios": scn_cnt,
            "runs_total": run_cnt,
            "runs_succeeded": succeeded_cnt,
            "members": member_cnt,
        },
        "recent_projects": [
            {
                "id": p.id,
                "name": p.name,
                "status": p.status,
                "currency": p.currency,
                "planning_horizon_months": p.planning_horizon_months,
                "is_synthetic_demo": p.is_synthetic_demo,
                "updated_at": p.updated_at.isoformat(),
            }
            for p in recent_projects
        ],
        "recent_runs": [
            {
                "id": r.id,
                "project_id": r.project_id,
                "run_type": r.run_type,
                "status": r.status,
                "iterations": r.iterations,
                "metrics_summary": r.metrics_summary_json or {},
                "created_at": r.created_at.isoformat(),
            }
            for r in recent_runs
        ],
        "recent_audit": [
            {
                "id": a.id,
                "action": a.action,
                "actor_email": a.actor_email,
                "entity_type": a.entity_type,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_audit
        ],
    }


# ---------------------------------------------------------------------------
# Audit & Governance
# ---------------------------------------------------------------------------
@router.get("/audit-events")
def list_audit_events(
    action: Optional[str] = None,
    limit: int = 100,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("audit:read")
    q = db.query(AuditEvent).filter(AuditEvent.organization_id == ctx.org_id)
    if action:
        q = q.filter(AuditEvent.action.ilike(f"%{action}%"))
    events = q.order_by(AuditEvent.created_at.desc()).limit(min(500, max(1, limit))).all()
    return {
        "events": [
            {
                "id": e.id,
                "actor_email": e.actor_email,
                "action": e.action,
                "entity_type": e.entity_type,
                "entity_id": e.entity_id,
                "metadata": e.metadata_json or {},
                "ip_address": e.ip_address,
                "correlation_id": e.correlation_id,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ]
    }


@router.get("/audit-events/export")
def export_audit_events(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("audit:export")
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.organization_id == ctx.org_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(1000)
        .all()
    )
    rows = [
        {
            "created_at": e.created_at.isoformat(),
            "actor_email": e.actor_email,
            "action": e.action,
            "entity_type": e.entity_type,
            "entity_id": e.entity_id or "",
            "ip_address": e.ip_address,
            "correlation_id": e.correlation_id,
            "metadata": e.metadata_json or {},
        }
        for e in events
    ]
    csv_bytes = generate_audit_csv_export(rows)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="futurescape-audit-events.csv"'},
    )


# ---------------------------------------------------------------------------
# Billing & Usage Metering
# ---------------------------------------------------------------------------
@router.get("/billing")
def get_billing(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("billing:read")
    sub = db.query(Subscription).filter(Subscription.organization_id == ctx.org_id).first()
    plan_key = sub.plan if sub else "starter"
    plan_info = PLAN_LIMITS.get(plan_key, PLAN_LIMITS["starter"])
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    def _sum(cat: str) -> float:
        return float(
            db.query(func.coalesce(func.sum(UsageRecord.quantity), 0.0))
            .filter(UsageRecord.organization_id == ctx.org_id, UsageRecord.category == cat, UsageRecord.created_at >= month_start)
            .scalar()
            or 0.0
        )

    seats = db.query(func.count(OrganizationMember.id)).filter(OrganizationMember.organization_id == ctx.org_id, OrganizationMember.is_active.is_(True)).scalar() or 0
    projects = db.query(func.count(Project.id)).filter(Project.organization_id == ctx.org_id).scalar() or 0

    return {
        "plan": plan_key,
        "status": sub.status if sub else "active",
        "plan_details": plan_info,
        "available_plans": PLAN_LIMITS,
        "usage": {
            "seats_used": seats,
            "projects_used": projects,
            "runs_this_month": int(_sum("run")),
            "compute_units_this_month": round(_sum("compute_units"), 2),
            "dataset_mb_this_month": round(_sum("dataset_bytes") / (1024 * 1024), 3),
            "exports_this_month": int(_sum("export")),
            "ai_calls_this_month": int(_sum("ai_call")),
        },
    }


class PlanChangeRequest(BaseModel):
    plan: str = Field(pattern="^(starter|professional|team|enterprise)$")


@router.post("/billing/plan")
def change_plan(
    payload: PlanChangeRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("billing:write")
    sub = db.query(Subscription).filter(Subscription.organization_id == ctx.org_id).first()
    if not sub:
        sub = Subscription(organization_id=ctx.org_id, plan=payload.plan, status="active")
        db.add(sub)
    else:
        sub.plan = payload.plan
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="billing.plan_changed",
        entity_type="subscription",
        entity_id=ctx.org_id,
        actor=ctx.user,
        metadata={"plan": payload.plan},
        request=request,
    )
    db.commit()
    return {"plan": sub.plan, "status": sub.status}


# ---------------------------------------------------------------------------
# API Keys, Webhooks (SSRF protected), Integrations
# ---------------------------------------------------------------------------
@router.get("/api-keys")
def list_api_keys(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("integration:read")
    keys = db.query(ApiKey).filter(ApiKey.organization_id == ctx.org_id).order_by(ApiKey.created_at.desc()).all()
    return {
        "api_keys": [
            {
                "id": k.id,
                "name": k.name,
                "key_prefix": k.key_prefix,
                "scopes": k.scopes_json or [],
                "is_revoked": k.is_revoked,
                "created_at": k.created_at.isoformat(),
            }
            for k in keys
        ]
    }


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    scopes: List[str] = Field(default_factory=lambda: ["run:read", "project:read"])


@router.post("/api-keys", status_code=201)
def create_api_key(
    payload: ApiKeyCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("integration:write")
    invalid_scopes = [sc for sc in payload.scopes if sc not in ALL_PERMISSIONS]
    if invalid_scopes:
        raise api_error(400, "INVALID_SCOPES", f"Unknown permission scope(s): {', '.join(invalid_scopes)}")
    raw_key = generate_opaque_token("fsk")
    k = ApiKey(
        organization_id=ctx.org_id,
        name=payload.name.strip(),
        key_prefix=raw_key[:12],
        key_hash=sha256_hex(raw_key),
        scopes_json=payload.scopes,
        created_by_user_id=ctx.user.id,
    )
    db.add(k)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="api_key.created",
        entity_type="api_key",
        entity_id=k.id,
        actor=ctx.user,
        metadata={"name": k.name, "scopes": payload.scopes},
        request=request,
    )
    db.commit()
    return {"id": k.id, "name": k.name, "key_prefix": k.key_prefix, "secret_once": raw_key, "scopes": k.scopes_json}


@router.post("/api-keys/{key_id}/revoke")
def revoke_api_key(key_id: str, request: Request, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("integration:write")
    k = db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.organization_id == ctx.org_id).first()
    if not k:
        raise api_error(404, "API_KEY_NOT_FOUND", "API key not found.")
    k.is_revoked = True
    record_audit(db, organization_id=ctx.org_id, action="api_key.revoked", entity_type="api_key", entity_id=k.id, actor=ctx.user, request=request)
    db.commit()
    return {"revoked": True}


@router.get("/webhooks")
def list_webhooks(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("integration:read")
    hooks = db.query(WebhookEndpoint).filter(WebhookEndpoint.organization_id == ctx.org_id).order_by(WebhookEndpoint.created_at.desc()).all()
    return {
        "webhooks": [
            {"id": w.id, "name": w.name, "url": w.url, "events": w.events_json, "is_active": w.is_active, "created_at": w.created_at.isoformat()}
            for w in hooks
        ]
    }


class WebhookCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    url: str = Field(min_length=8, max_length=500)
    events: List[str] = Field(default_factory=lambda: ["run.succeeded", "approval.approved"])


@router.post("/webhooks", status_code=201)
def create_webhook(
    payload: WebhookCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("integration:write")
    ok, reason = validate_outbound_url(payload.url, allow_http_in_dev=False)
    if not ok:
        raise api_error(400, "INVALID_WEBHOOK_URL", f"SSRF protection rejected webhook URL: {reason}")
    secret = generate_opaque_token("whsec")
    w = WebhookEndpoint(
        organization_id=ctx.org_id,
        name=payload.name.strip(),
        url=payload.url.strip(),
        events_json=payload.events,
        secret_hash=sha256_hex(secret),
        is_active=True,
    )
    db.add(w)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="webhook.created",
        entity_type="webhook",
        entity_id=w.id,
        actor=ctx.user,
        metadata={"url": w.url, "events": payload.events},
        request=request,
    )
    db.commit()
    return {"id": w.id, "name": w.name, "url": w.url, "signing_secret_once": secret}


@router.get("/integrations")
def list_integrations(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("integration:read")
    items = db.query(Integration).filter(Integration.organization_id == ctx.org_id).order_by(Integration.created_at.desc()).all()
    return {
        "integrations": [
            {"id": i.id, "provider": i.provider, "name": i.name, "status": i.status, "config": i.config_json, "created_at": i.created_at.isoformat()}
            for i in items
        ]
    }


@router.get("/notifications")
def list_notifications(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = (
        db.query(Notification)
        .filter(Notification.organization_id == ctx.org_id)
        .order_by(Notification.created_at.desc())
        .limit(30)
        .all()
    )
    return {
        "notifications": [
            {"id": n.id, "title": n.title, "body": n.body, "severity": n.severity, "is_read": n.is_read, "created_at": n.created_at.isoformat()}
            for n in rows
        ]
    }


class FeedbackCreateRequest(BaseModel):
    category: str = "feedback"
    subject: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=2, max_length=3000)


@router.post("/feedback", status_code=201)
def submit_feedback(payload: FeedbackCreateRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    item = FeedbackItem(
        organization_id=ctx.org_id,
        user_id=ctx.user.id,
        category=payload.category,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
    )
    db.add(item)
    db.commit()
    return {"id": item.id, "status": item.status}


class ConnectionTestRequest(BaseModel):
    targets: Optional[List[str]] = None


@router.get("/health/detailed")
def health_detailed(ctx: AuthContext = Depends(get_auth_context)):
    s = get_settings()
    summary = get_static_config_summary()
    return {
        "status": "ok",
        "api_version": s.API_VERSION,
        "engine_version": s.ENGINE_VERSION,
        "storage_backend": s.STORAGE_BACKEND,
        "redis_configured": bool(s.REDIS_URL),
        "firebase_configured": bool(s.FIREBASE_PROJECT_ID),
        "copilot_provider": s.COPILOT_PROVIDER,
        "providers_configured": summary["providers_configured"],
    }


@router.get("/health/metrics")
def health_metrics(ctx: AuthContext = Depends(get_auth_context)):
    """Authenticated runtime request, error-rate, and latency telemetry for system health monitoring."""
    ctx.require("org:read")
    return metrics.snapshot()


@router.get("/health/connections")
def get_connections_status(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    """Return real backend, database, storage, and config status (zero secrets exposed)."""
    ctx.require("org:read")
    core = run_all_connection_tests(db, targets=["database", "storage", "s3", "redis", "firebase"])
    cfg = get_static_config_summary()
    for prov, label in [("stripe", "Stripe Billing API"), ("gemini", "Google Gemini API"), ("anthropic", "Anthropic Claude API"), ("openai", "OpenAI API")]:
        configured = cfg["providers_configured"][prov]
        core["services"][prov] = {
            "service": prov,
            "label": label,
            "status": "Disconnected" if not configured else "Configured",
            "configured": configured,
            "latency_ms": None,
            "message": (
                f"{prov.upper()}_API_KEY is configured. Click 'Test Live Connections' to verify."
                if configured
                else f"{prov.upper()}_API_KEY is not set in environment."
            ),
        }
    return core


@router.post("/health/connections/test")
def test_connections_live(
    payload: ConnectionTestRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    """Actively probe database read/write, object storage, Redis, Firebase, and AI provider keys."""
    ctx.require("org:write")
    rate_limiter.check(f"conntest:{ctx.org_id}", max_requests=15, window_seconds=60)
    result = run_all_connection_tests(db, targets=payload.targets)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="system.connections_tested",
        entity_type="organization",
        entity_id=ctx.org_id,
        actor=ctx.user,
        metadata={
            "overall_status": result["summary"]["overall_status"],
            "statuses": {k: v["status"] for k, v in result["services"].items()},
        },
        request=request,
    )
    db.commit()
    return result
