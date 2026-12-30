from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, record_audit
from app.core.errors import api_error
from app.core.rate_limit import rate_limiter
from app.core.security import detect_prompt_injection, redact_pii, validate_http_url
from app.engine.startup_sim import (
    INDUSTRY_PACKS,
    calculate_tam_sam_som,
    evaluate_risk_warnings,
    run_hiring_simulation,
    run_survival_simulation,
    run_what_if_grid,
)
from app.models.startup_entities import (
    ActionPlanTask,
    BusinessProfile,
    CompetitorRecord,
    DecisionMemory,
    DigitalTwinSnapshot,
    MarketEstimate,
    RiskAlert,
)


router = APIRouter(prefix="/startup", tags=["startup-intelligence"])


def _get_or_create_profile(db: Session, ctx: AuthContext) -> BusinessProfile:
    prof = db.query(BusinessProfile).filter(BusinessProfile.organization_id == ctx.org_id).first()
    if not prof:
        prof = BusinessProfile(
            organization_id=ctx.org_id,
            industry_pack="startup",
            is_synthetic=ctx.organization.is_demo,
            data_source_note="Synthetic demo baseline" if ctx.organization.is_demo else "Default starter baseline (update with your real numbers)",
        )
        db.add(prof)
        db.commit()
        db.refresh(prof)
    return prof


def _serialize_profile(p: BusinessProfile) -> Dict[str, Any]:
    burn = max(0.0, p.monthly_expenses - p.monthly_revenue)
    runway = 999.0 if burn <= 0 else round(p.available_capital / burn, 1)
    return {
        "id": p.id,
        "industry_pack": p.industry_pack,
        "available_capital": p.available_capital,
        "monthly_revenue": p.monthly_revenue,
        "monthly_expenses": p.monthly_expenses,
        "monthly_burn": round(burn, 2),
        "static_runway_months": runway,
        "monthly_growth_rate": p.monthly_growth_rate,
        "monthly_churn_rate": p.monthly_churn_rate,
        "customer_count": p.customer_count,
        "marketing_spend_monthly": p.marketing_spend_monthly,
        "employee_count": p.employee_count,
        "salaries_monthly": p.salaries_monthly,
        "operating_costs_monthly": p.operating_costs_monthly,
        "inventory_value": p.inventory_value,
        "other_obligations_monthly": p.other_obligations_monthly,
        "data_source_note": p.data_source_note,
        "is_synthetic": p.is_synthetic,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


@router.get("/industries")
def list_industry_packs():
    return {"industries": INDUSTRY_PACKS}


@router.get("/profile")
def get_profile(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    return {"profile": _serialize_profile(_get_or_create_profile(db, ctx))}


class ProfileUpdateRequest(BaseModel):
    industry_pack: Optional[str] = None
    available_capital: Optional[float] = Field(default=None, ge=0)
    monthly_revenue: Optional[float] = Field(default=None, ge=0)
    monthly_expenses: Optional[float] = Field(default=None, ge=0)
    monthly_growth_rate: Optional[float] = Field(default=None, ge=-0.5, le=1.0)
    monthly_churn_rate: Optional[float] = Field(default=None, ge=0, le=0.95)
    customer_count: Optional[int] = Field(default=None, ge=0)
    marketing_spend_monthly: Optional[float] = Field(default=None, ge=0)
    employee_count: Optional[int] = Field(default=None, ge=0)
    salaries_monthly: Optional[float] = Field(default=None, ge=0)
    operating_costs_monthly: Optional[float] = Field(default=None, ge=0)
    inventory_value: Optional[float] = Field(default=None, ge=0)
    other_obligations_monthly: Optional[float] = Field(default=None, ge=0)
    data_source_note: Optional[str] = None


@router.put("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("project:write")
    prof = _get_or_create_profile(db, ctx)
    for field in (
        "industry_pack", "available_capital", "monthly_revenue", "monthly_expenses",
        "monthly_growth_rate", "monthly_churn_rate", "customer_count",
        "marketing_spend_monthly", "employee_count", "salaries_monthly",
        "operating_costs_monthly", "inventory_value", "other_obligations_monthly", "data_source_note",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(prof, field, val)
    prof.updated_by_user_id = ctx.user.id
    if not ctx.organization.is_demo:
        prof.is_synthetic = False
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="business_profile.updated",
        entity_type="business_profile",
        entity_id=prof.id,
        actor=ctx.user,
        request=request,
    )
    db.commit()
    db.refresh(prof)
    return {"profile": _serialize_profile(prof)}


# ---------------------------------------------------------------------------
# Survival Simulator, Runway Prediction, Hiring, What-If Grid
# ---------------------------------------------------------------------------
class SurvivalRequest(BaseModel):
    available_capital: Optional[float] = Field(default=None, ge=0)
    monthly_revenue: Optional[float] = Field(default=None, ge=0)
    operating_costs: Optional[float] = Field(default=None, ge=0)
    marketing_spend: Optional[float] = Field(default=None, ge=0)
    salaries_monthly: Optional[float] = Field(default=None, ge=0)
    other_obligations: Optional[float] = Field(default=None, ge=0)
    monthly_growth_rate: Optional[float] = Field(default=None, ge=-0.5, le=1.0)
    monthly_churn_rate: Optional[float] = Field(default=None, ge=0, le=0.95)
    expense_growth_rate: float = Field(default=0.015, ge=-0.2, le=0.5)
    horizon_months: int = Field(default=18, ge=3, le=60)
    iterations: int = Field(default=1000, ge=100, le=10000)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)


@router.post("/survival")
def survival_sim(
    payload: SurvivalRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("run:create")
    p = _get_or_create_profile(db, ctx)
    res = run_survival_simulation(
        available_capital=payload.available_capital if payload.available_capital is not None else p.available_capital,
        monthly_revenue=payload.monthly_revenue if payload.monthly_revenue is not None else p.monthly_revenue,
        operating_costs=payload.operating_costs if payload.operating_costs is not None else p.operating_costs_monthly,
        marketing_spend=payload.marketing_spend if payload.marketing_spend is not None else p.marketing_spend_monthly,
        salaries_monthly=payload.salaries_monthly if payload.salaries_monthly is not None else p.salaries_monthly,
        other_obligations=payload.other_obligations if payload.other_obligations is not None else p.other_obligations_monthly,
        monthly_growth_rate=payload.monthly_growth_rate if payload.monthly_growth_rate is not None else p.monthly_growth_rate,
        monthly_churn_rate=payload.monthly_churn_rate if payload.monthly_churn_rate is not None else p.monthly_churn_rate,
        expense_growth_rate=payload.expense_growth_rate,
        horizon_months=payload.horizon_months,
        iterations=payload.iterations,
        seed=payload.seed,
    )
    return {"simulation": res, "is_synthetic": p.is_synthetic}


class HiringRequest(BaseModel):
    hires_count: int = Field(default=2, ge=1, le=50)
    avg_annual_salary: float = Field(default=72000.0, ge=0)
    benefits_pct: float = Field(default=0.22, ge=0, le=1.0)
    recruiting_fee_per_hire: float = Field(default=5000.0, ge=0)
    onboarding_cost_per_hire: float = Field(default=3500.0, ge=0)
    ramp_months: int = Field(default=3, ge=1, le=24)
    expected_monthly_rev_per_hire: float = Field(default=9500.0, ge=0)
    horizon_months: int = Field(default=18, ge=6, le=48)


@router.post("/hiring")
def hiring_sim(payload: HiringRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("run:create")
    p = _get_or_create_profile(db, ctx)
    res = run_hiring_simulation(
        available_capital=p.available_capital,
        monthly_revenue=p.monthly_revenue,
        current_expenses=p.monthly_expenses,
        monthly_growth_rate=p.monthly_growth_rate,
        hires_count=payload.hires_count,
        avg_annual_salary=payload.avg_annual_salary,
        benefits_pct=payload.benefits_pct,
        recruiting_fee_per_hire=payload.recruiting_fee_per_hire,
        onboarding_cost_per_hire=payload.onboarding_cost_per_hire,
        ramp_months=payload.ramp_months,
        expected_monthly_rev_per_hire=payload.expected_monthly_rev_per_hire,
        horizon_months=payload.horizon_months,
    )
    return {"simulation": res, "profile": _serialize_profile(p)}


class WhatIfRequest(BaseModel):
    horizon_months: int = Field(default=12, ge=3, le=48)
    mktg_multipliers: Optional[List[float]] = None
    price_multipliers: Optional[List[float]] = None
    expense_multipliers: Optional[List[float]] = None


@router.post("/what-if")
def what_if_grid(payload: WhatIfRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("run:create")
    p = _get_or_create_profile(db, ctx)
    res = run_what_if_grid(
        available_capital=p.available_capital,
        monthly_revenue=p.monthly_revenue,
        monthly_expenses=p.monthly_expenses,
        marketing_spend=p.marketing_spend_monthly,
        monthly_growth_rate=p.monthly_growth_rate,
        monthly_churn_rate=p.monthly_churn_rate,
        horizon_months=payload.horizon_months,
        mktg_multipliers=payload.mktg_multipliers,
        price_multipliers=payload.price_multipliers,
        expense_multipliers=payload.expense_multipliers,
    )
    return {"grid": res, "is_synthetic": p.is_synthetic}


# ---------------------------------------------------------------------------
# Business Digital Twin & Snapshots
# ---------------------------------------------------------------------------
@router.get("/digital-twin")
def get_digital_twin(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    p = _get_or_create_profile(db, ctx)
    sp = _serialize_profile(p)
    missing = []
    if p.available_capital <= 0:
        missing.append("available_capital")
    if p.monthly_revenue <= 0:
        missing.append("monthly_revenue")
    if p.employee_count <= 0:
        missing.append("employee_count")
    if p.inventory_value <= 0 and p.industry_pack in ("ecommerce", "manufacturing"):
        missing.append("inventory_value")
    completeness = round(max(20.0, 100.0 - len(missing) * 15.0), 1)
    snapshots = (
        db.query(DigitalTwinSnapshot)
        .filter(DigitalTwinSnapshot.organization_id == ctx.org_id)
        .order_by(DigitalTwinSnapshot.version_number.desc())
        .limit(10)
        .all()
    )
    nodes = [
        {"id": "capital", "label": "Capital & Cash", "value": p.available_capital, "unit": "USD", "group": "finance"},
        {"id": "revenue", "label": "Monthly Revenue", "value": p.monthly_revenue, "unit": "USD/mo", "group": "growth"},
        {"id": "expenses", "label": "Operating Burn", "value": p.monthly_expenses, "unit": "USD/mo", "group": "finance"},
        {"id": "customers", "label": "Active Customers", "value": p.customer_count, "unit": "cust", "group": "growth"},
        {"id": "marketing", "label": "Marketing Engine", "value": p.marketing_spend_monthly, "unit": "USD/mo", "group": "growth"},
        {"id": "team", "label": "Team & Payroll", "value": p.employee_count, "unit": "people", "group": "ops"},
        {"id": "operations", "label": "Core Operations", "value": p.operating_costs_monthly, "unit": "USD/mo", "group": "ops"},
        {"id": "inventory", "label": "Inventory Buffer", "value": p.inventory_value, "unit": "USD", "group": "ops"},
    ]
    return {
        "twin": {
            "profile": sp,
            "completeness_score": completeness,
            "missing_fields": missing,
            "nodes": nodes,
            "last_updated": sp["updated_at"],
            "note": "Read-only digital twin model — hypothetical experiments never alter live company operations.",
        },
        "snapshots": [
            {
                "id": s.id,
                "version_number": s.version_number,
                "completeness_score": s.completeness_score,
                "notes": s.notes,
                "created_at": s.created_at.isoformat(),
            }
            for s in snapshots
        ],
    }


@router.post("/digital-twin/snapshot", status_code=201)
def create_twin_snapshot(
    notes: str = "Manual digital twin checkpoint",
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("project:write")
    twin = get_digital_twin(ctx, db)["twin"]
    count = db.query(DigitalTwinSnapshot).filter(DigitalTwinSnapshot.organization_id == ctx.org_id).count()
    snap = DigitalTwinSnapshot(
        organization_id=ctx.org_id,
        version_number=count + 1,
        state_json=twin["profile"],
        completeness_score=twin["completeness_score"],
        missing_fields_json=twin["missing_fields"],
        notes=notes[:500],
        created_by_user_id=ctx.user.id,
    )
    db.add(snap)
    db.commit()
    return {"id": snap.id, "version_number": snap.version_number, "created_at": snap.created_at.isoformat()}


# ---------------------------------------------------------------------------
# AI Risk Early Warnings
# ---------------------------------------------------------------------------
@router.get("/warnings")
def list_warnings(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    alerts = (
        db.query(RiskAlert)
        .filter(RiskAlert.organization_id == ctx.org_id)
        .order_by(RiskAlert.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "warnings": [
            {
                "id": a.id,
                "category": a.category,
                "severity": a.severity,
                "metric_name": a.metric_name,
                "current_value": a.current_value,
                "threshold_value": a.threshold_value,
                "title": a.title,
                "explanation": a.explanation,
                "supporting_data": a.supporting_data_json,
                "status": a.status,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ]
    }


@router.post("/warnings/evaluate")
def run_warning_evaluation(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("run:create")
    p = _get_or_create_profile(db, ctx)
    found = evaluate_risk_warnings(_serialize_profile(p))
    # Clear old open alerts and replace with freshly evaluated alerts (strictly data-driven)
    db.query(RiskAlert).filter(RiskAlert.organization_id == ctx.org_id, RiskAlert.status == "open").delete()
    created = []
    for item in found:
        al = RiskAlert(
            organization_id=ctx.org_id,
            category=item["category"],
            severity=item["severity"],
            metric_name=item["metric_name"],
            current_value=item["current_value"],
            threshold_value=item["threshold_value"],
            title=item["title"],
            explanation=item["explanation"],
            supporting_data_json=item["supporting_data"],
            status="open",
        )
        db.add(al)
        created.append(item)
    db.commit()
    return {"evaluated_count": len(created), "warnings": created}


@router.patch("/warnings/{alert_id}")
def update_warning_status(alert_id: str, status: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:write")
    al = db.query(RiskAlert).filter(RiskAlert.id == alert_id, RiskAlert.organization_id == ctx.org_id).first()
    if not al:
        raise api_error(404, "ALERT_NOT_FOUND", "Risk alert not found.")
    if status not in ("open", "acknowledged", "resolved"):
        raise api_error(400, "INVALID_STATUS", "Invalid alert status.")
    al.status = status
    db.commit()
    return {"id": al.id, "status": al.status}


# ---------------------------------------------------------------------------
# Decision Memory & Decision Regret Analyzer
# ---------------------------------------------------------------------------
class DecisionCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    objective: str = ""
    chosen_option: str = ""
    expected_profit: Optional[float] = None
    expected_runway_months: Optional[float] = None
    actual_profit: Optional[float] = None
    actual_runway_months: Optional[float] = None
    lessons_learned: str = ""
    assumptions: Dict[str, Any] = Field(default_factory=dict)


@router.get("/decisions")
def list_decisions(q: str = "", ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    query = db.query(DecisionMemory).filter(DecisionMemory.organization_id == ctx.org_id)
    if q.strip():
        query = query.filter(DecisionMemory.title.ilike(f"%{q.strip()}%"))
    rows = query.order_by(DecisionMemory.created_at.desc()).limit(100).all()
    out = []
    for d in rows:
        regret_profit = None
        if d.expected_profit is not None and d.actual_profit is not None:
            regret_profit = round(d.actual_profit - d.expected_profit, 2)
        out.append(
            {
                "id": d.id,
                "title": d.title,
                "objective": d.objective,
                "chosen_option": d.chosen_option,
                "expected_profit": d.expected_profit,
                "expected_runway_months": d.expected_runway_months,
                "actual_profit": d.actual_profit,
                "actual_runway_months": d.actual_runway_months,
                "forecast_error_profit": regret_profit,
                "assumptions": d.assumptions_json,
                "lessons_learned": d.lessons_learned,
                "status": d.status,
                "created_at": d.created_at.isoformat(),
            }
        )
    return {"decisions": out}


@router.post("/decisions", status_code=201)
def create_decision(payload: DecisionCreateRequest, request: Request, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:write")
    d = DecisionMemory(
        organization_id=ctx.org_id,
        title=payload.title.strip(),
        objective=payload.objective,
        chosen_option=payload.chosen_option,
        expected_profit=payload.expected_profit,
        expected_runway_months=payload.expected_runway_months,
        actual_profit=payload.actual_profit,
        actual_runway_months=payload.actual_runway_months,
        lessons_learned=payload.lessons_learned,
        assumptions_json=payload.assumptions,
        created_by_user_id=ctx.user.id,
    )
    db.add(d)
    record_audit(db, organization_id=ctx.org_id, action="decision.recorded", entity_type="decision_memory", entity_id=d.id, actor=ctx.user, request=request)
    db.commit()
    return {"id": d.id, "title": d.title}


# ---------------------------------------------------------------------------
# Competitor Intelligence (strictly cited, never fabricated)
# ---------------------------------------------------------------------------
class CompetitorCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    website: str = ""
    pricing_summary: str = ""
    product_comparison: str = ""
    recent_announcement: str = ""
    source_url: str = Field(min_length=4, max_length=400)
    collected_date: Optional[str] = None


@router.get("/competitors")
def list_competitors(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    rows = db.query(CompetitorRecord).filter(CompetitorRecord.organization_id == ctx.org_id).order_by(CompetitorRecord.created_at.desc()).all()
    return {
        "competitors": [
            {
                "id": c.id,
                "name": c.name,
                "website": c.website,
                "pricing_summary": c.pricing_summary,
                "product_comparison": c.product_comparison,
                "recent_announcement": c.recent_announcement,
                "source_url": c.source_url,
                "collected_date": c.collected_date,
            }
            for c in rows
        ]
    }


@router.post("/competitors", status_code=201)
def create_competitor(payload: CompetitorCreateRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:write")
    ok_src, src_err = validate_http_url(payload.source_url, allow_empty=False)
    if not ok_src:
        raise api_error(400, "INVALID_URL", f"Source URL invalid: {src_err}")
    ok_web, web_err = validate_http_url(payload.website, allow_empty=True)
    if not ok_web:
        raise api_error(400, "INVALID_URL", f"Website URL invalid: {web_err}")
    c = CompetitorRecord(
        organization_id=ctx.org_id,
        name=payload.name.strip(),
        website=payload.website.strip(),
        pricing_summary=payload.pricing_summary,
        product_comparison=payload.product_comparison,
        recent_announcement=payload.recent_announcement,
        source_url=payload.source_url.strip(),
        collected_date=payload.collected_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        created_by_user_id=ctx.user.id,
    )
    db.add(c)
    db.commit()
    return {"id": c.id, "name": c.name}


@router.delete("/competitors/{comp_id}")
def delete_competitor(comp_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:write")
    c = db.query(CompetitorRecord).filter(CompetitorRecord.id == comp_id, CompetitorRecord.organization_id == ctx.org_id).first()
    if not c:
        raise api_error(404, "NOT_FOUND", "Competitor record not found.")
    db.delete(c)
    db.commit()
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Market Opportunity Simulator (TAM / SAM / SOM)
# ---------------------------------------------------------------------------
class MarketCreateRequest(BaseModel):
    segment_name: str = Field(min_length=2, max_length=180)
    total_accounts: float = Field(ge=0)
    serviceable_pct: float = Field(ge=0, le=100)
    obtainable_share_pct: float = Field(ge=0, le=100)
    annual_arpu: float = Field(ge=0)
    data_source: str = "Internal market estimate"
    estimate_type: str = Field(default="estimate", pattern="^(verified|estimate)$")


@router.get("/markets")
def list_markets(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    rows = db.query(MarketEstimate).filter(MarketEstimate.organization_id == ctx.org_id).order_by(MarketEstimate.created_at.desc()).all()
    return {
        "markets": [
            {
                "id": m.id,
                "segment_name": m.segment_name,
                "total_accounts": m.total_accounts,
                "serviceable_pct": m.serviceable_pct,
                "obtainable_share_pct": m.obtainable_share_pct,
                "annual_arpu": m.annual_arpu,
                "tam_value": m.tam_value,
                "sam_value": m.sam_value,
                "som_value": m.som_value,
                "data_source": m.data_source,
                "estimate_type": m.estimate_type,
            }
            for m in rows
        ]
    }


@router.post("/markets", status_code=201)
def create_market(payload: MarketCreateRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:write")
    calc = calculate_tam_sam_som(payload.total_accounts, payload.serviceable_pct, payload.obtainable_share_pct, payload.annual_arpu)
    m = MarketEstimate(
        organization_id=ctx.org_id,
        segment_name=payload.segment_name.strip(),
        total_accounts=payload.total_accounts,
        serviceable_pct=payload.serviceable_pct,
        obtainable_share_pct=payload.obtainable_share_pct,
        annual_arpu=payload.annual_arpu,
        tam_value=calc["tam"],
        sam_value=calc["sam"],
        som_value=calc["som"],
        data_source=payload.data_source,
        estimate_type=payload.estimate_type,
        created_by_user_id=ctx.user.id,
    )
    db.add(m)
    db.commit()
    return {"id": m.id, **calc}


# ---------------------------------------------------------------------------
# AI Action Planner (with human approval gate)
# ---------------------------------------------------------------------------
class ActionCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    description: str = ""
    priority: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    owner_name: str = "Founder"
    deadline: Optional[str] = None
    expected_outcome: str = ""


class ActionUpdateRequest(BaseModel):
    approval_status: Optional[str] = Field(default=None, pattern="^(pending_approval|approved|rejected)$")
    completion_status: Optional[str] = Field(default=None, pattern="^(todo|in_progress|done)$")


@router.get("/actions")
def list_actions(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    rows = db.query(ActionPlanTask).filter(ActionPlanTask.organization_id == ctx.org_id).order_by(ActionPlanTask.created_at.desc()).all()
    return {
        "actions": [
            {
                "id": a.id,
                "title": a.title,
                "description": a.description,
                "priority": a.priority,
                "owner_name": a.owner_name,
                "deadline": a.deadline,
                "expected_outcome": a.expected_outcome,
                "approval_status": a.approval_status,
                "completion_status": a.completion_status,
            }
            for a in rows
        ]
    }


@router.post("/actions", status_code=201)
def create_action(payload: ActionCreateRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:write")
    a = ActionPlanTask(
        organization_id=ctx.org_id,
        title=payload.title.strip(),
        description=payload.description,
        priority=payload.priority,
        owner_name=payload.owner_name,
        deadline=payload.deadline,
        expected_outcome=payload.expected_outcome,
        approval_status="pending_approval",
        completion_status="todo",
        created_by_user_id=ctx.user.id,
    )
    db.add(a)
    db.commit()
    return {"id": a.id, "approval_status": a.approval_status}


@router.patch("/actions/{action_id}")
def update_action(action_id: str, payload: ActionUpdateRequest, request: Request, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    a = db.query(ActionPlanTask).filter(ActionPlanTask.id == action_id, ActionPlanTask.organization_id == ctx.org_id).first()
    if not a:
        raise api_error(404, "ACTION_NOT_FOUND", "Action task not found.")
    if payload.approval_status is not None:
        ctx.require("approval:decide")
        a.approval_status = payload.approval_status
        a.approved_by_user_id = ctx.user.id
        record_audit(db, organization_id=ctx.org_id, action=f"action.{payload.approval_status}", entity_type="action_plan_task", entity_id=a.id, actor=ctx.user, request=request)
    if payload.completion_status is not None:
        ctx.require("project:write")
        a.completion_status = payload.completion_status
    db.commit()
    return {"id": a.id, "approval_status": a.approval_status, "completion_status": a.completion_status}


# ---------------------------------------------------------------------------
# AI Startup Co-Founder & Autonomous Scenario Agent (tool-grounded, safe)
# ---------------------------------------------------------------------------
class CoFounderRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)


@router.post("/cofounder")
def ask_cofounder(payload: CoFounderRequest, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("copilot:use")
    rate_limiter.check(f"cofounder:{ctx.org_id}", max_requests=40, window_seconds=60)

    hits = detect_prompt_injection(payload.question)
    if hits:
        return {
            "status": "blocked",
            "injection_detected": True,
            "answer": "Request blocked by Futurescape prompt-injection protection. Please ask a standard business strategy question.",
            "agent_steps": [{"step": "security_guard", "status": "blocked"}],
            "recommendations": [],
            "supporting_data": {},
        }

    sanitized, redacted_n = redact_pii(payload.question) if ctx.organization.ai_redact_pii else (payload.question, 0)
    prof = _get_or_create_profile(db, ctx)
    sp = _serialize_profile(prof)
    surv = run_survival_simulation(
        available_capital=prof.available_capital,
        monthly_revenue=prof.monthly_revenue,
        operating_costs=prof.operating_costs_monthly,
        marketing_spend=prof.marketing_spend_monthly,
        salaries_monthly=prof.salaries_monthly,
        other_obligations=prof.other_obligations_monthly,
        monthly_growth_rate=prof.monthly_growth_rate,
        monthly_churn_rate=prof.monthly_churn_rate,
        horizon_months=18,
        iterations=500,
        seed=42,
    )
    alerts = evaluate_risk_warnings(sp)
    decisions_cnt = db.query(DecisionMemory).filter(DecisionMemory.organization_id == ctx.org_id).count()

    recs = []
    if surv["cash_shortage_probability"] > 0.25:
        recs.append(
            f"Cash shortage probability over 18 months is {surv['cash_shortage_probability'] * 100:.1f}%. "
            f"Evaluate the 'Lean Survival (-20% Spend)' strategy (ending cash ${surv['strategies'][1]['ending_cash']:,.0f})."
        )
    if sp["monthly_churn_rate"] > 0.05:
        recs.append(f"Churn at {sp['monthly_churn_rate'] * 100:.1f}%/mo limits compounding. Prioritize onboarding & retention before scaling paid spend.")
    if not recs:
        recs.append(
            f"Current P50 18-month ending cash is ${surv['ending_cash_p50']:,.0f} with {surv['cash_shortage_probability'] * 100:.1f}% shortage risk. "
            "Test hiring or +20% marketing scenarios inside What-If Grid."
        )

    runway_str = "Cash Positive" if sp["static_runway_months"] >= 999 else f"{sp['static_runway_months']} mo"
    answer = (
        f"**Co-Founder Analysis** (grounded in your live Business Profile — `{'SYNTHETIC DEMO' if prof.is_synthetic else 'LIVE ORG DATA'}`):\n\n"
        f"- **Cash Burn & Runway:** ${sp['monthly_burn']:,.0f}/mo burn • static runway "
        f"**{runway_str}**.\n"
        f"- **18-Month Monte Carlo (500 runs, seed 42):** Cash shortage probability **{surv['cash_shortage_probability'] * 100:.1f}%** • "
        f"P10 ending cash **${surv['ending_cash_p10']:,.0f}** • P50 **${surv['ending_cash_p50']:,.0f}** • P90 **${surv['ending_cash_p90']:,.0f}**.\n"
        f"- **Active Risk Flags:** {len(alerts)} detected • Historical Decisions in Memory: {decisions_cnt}.\n\n"
        f"**Question Reviewed:** _{sanitized}_\n\n"
        "**Recommended Next Actions (require human approval before execution):**\n" + "\n".join(f"• {r}" for r in recs)
    )

    return {
        "status": "ok",
        "injection_detected": False,
        "redacted_pii_count": redacted_n,
        "answer": answer,
        "agent_steps": [
            {"step": "1. Load authorized business profile", "status": "done"},
            {"step": "2. Evaluate risk warnings", "status": "done", "alerts": len(alerts)},
            {"step": "3. Execute seeded Monte Carlo survival run (500 iter)", "status": "done"},
            {"step": "4. Generate recommendations & request human approval", "status": "awaiting_approval"},
        ],
        "recommendations": recs,
        "supporting_data": {
            "profile": sp,
            "cash_shortage_probability": surv["cash_shortage_probability"],
            "ending_cash_p50": surv["ending_cash_p50"],
            "alerts": alerts,
        },
        "requires_human_approval": True,
    }
