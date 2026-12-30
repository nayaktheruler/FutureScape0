from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.storage import storage
from app.engine.model_templates import get_template
from app.engine.simulator import ENGINE_VERSION, run_deterministic
from app.engine.validator import validate_model_spec
from app.models.entities import (
    ActualRecord,
    Approval,
    AuditEvent,
    Comment,
    DataQualityReport,
    Dataset,
    DatasetVersion,
    Integration,
    ModelEdge,
    ModelVariable,
    ModelVersion,
    Notification,
    Organization,
    OrganizationMember,
    Permission,
    Project,
    Role,
    Scenario,
    ScenarioSnapshot,
    SimulationModel,
    SimulationRun,
    Subscription,
    UsageRecord,
    User,
)
from app.core.rbac import ALL_PERMISSIONS, ROLE_DEFINITIONS
from app.services.data_profiler import profile_dataframe
from app.services.queue import process_simulation_run


def seed_roles_and_permissions(db: Session) -> None:
    existing_roles = {r.name for r in db.query(Role).all()}
    for r in ROLE_DEFINITIONS:
        if r["name"] not in existing_roles:
            db.add(Role(name=r["name"], label=r["label"], description=r["description"]))

    existing_perms = {p.code for p in db.query(Permission).all()}
    for p in sorted(ALL_PERMISSIONS):
        if p not in existing_perms:
            db.add(Permission(code=p, description=p))
    db.commit()


def seed_demo_tenant(db: Session) -> None:
    """Create an explicitly labeled SYNTHETIC demo organization with real engine-calculated runs."""
    seed_roles_and_permissions(db)

    demo_org = db.query(Organization).filter(Organization.slug == "northstar-demo").first()
    if demo_org:
        return

    # Demo user (explicitly synthetic credentials documented in README)
    demo_user = db.query(User).filter(User.email == "demo@futurescape.local").first()
    if not demo_user:
        demo_user = User(
            email="demo@futurescape.local",
            full_name="Maya Chen (Demo Owner)",
            password_hash=hash_password("DemoPass123!"),
            email_verified=True,
            is_active=True,
        )
        db.add(demo_user)
        db.flush()

    analyst_user = db.query(User).filter(User.email == "analyst@futurescape.local").first()
    if not analyst_user:
        analyst_user = User(
            email="analyst@futurescape.local",
            full_name="Sam Rivera (Demo Analyst)",
            password_hash=hash_password("DemoPass123!"),
            email_verified=True,
            is_active=True,
        )
        db.add(analyst_user)
        db.flush()

    demo_org = Organization(
        name="Northstar Goods Co. [SYNTHETIC DEMO]",
        slug="northstar-demo",
        industry="SME Commerce & Subscriptions",
        company_size="11-50",
        currency="USD",
        timezone="UTC",
        default_horizon_months=12,
        is_demo=True,
        retention_days=365,
        ai_external_consent=False,
        ai_redact_pii=True,
    )
    db.add(demo_org)
    db.flush()

    db.add(OrganizationMember(organization_id=demo_org.id, user_id=demo_user.id, role="owner", is_active=True))
    db.add(OrganizationMember(organization_id=demo_org.id, user_id=analyst_user.id, role="analyst", is_active=True))
    db.add(Subscription(organization_id=demo_org.id, plan="team", status="active"))

    project = Project(
        organization_id=demo_org.id,
        name="Q1 +15% Price Increase Decision [Synthetic]",
        description="Evaluate increasing our flagship product bundle price by 15% ($120 -> $138) while adjusting marketing spend to defend acquisition velocity.",
        decision_statement="Should Northstar raise unit price by 15% next quarter, and how much marketing budget protects net profit and cash runway under churn uncertainty?",
        business_unit="Commercial & Revenue",
        owner_user_id=demo_user.id,
        stakeholders_json=["CEO", "Head of Finance", "Growth Lead"],
        decision_deadline="2027-01-30",
        planning_horizon_months=12,
        currency="USD",
        success_metrics_json=["Cumulative Net Profit > $200k", "Ending Customers >= 390", "Probability of negative profit < 10%"],
        risk_tolerance="moderate",
        confidentiality="internal",
        status="in_review",
        is_synthetic_demo=True,
    )
    db.add(project)
    db.flush()

    # Create synthetic historical dataset & run real profiler
    csv_text = (
        "month,customers,price,units_per_customer,variable_cost_per_unit,fixed_cost_monthly,marketing_spend_monthly,churn_rate_monthly,revenue\n"
        "2026-07,385,120,1.22,38.0,23500,8200,0.044,56364\n"
        "2026-08,392,120,1.24,38.2,23500,8500,0.046,58330\n"
        "2026-09,401,120,1.25,37.9,24000,8800,0.045,60150\n"
        "2026-10,409,120,1.26,38.1,24000,9000,0.043,61841\n"
        "2026-11,414,120,1.24,38.0,24000,9000,0.047,61603\n"
        "2026-12,420,120,1.25,38.0,24000,9000,0.045,63000\n"
    )
    csv_bytes = csv_text.encode("utf-8")
    ds_key = storage.put_bytes(demo_org.id, "datasets", "csv", csv_bytes)
    df = pd.read_csv(io.BytesIO(csv_bytes))
    profile, cols_meta, preview_rows = profile_dataframe(df)

    ds = Dataset(
        organization_id=demo_org.id,
        project_id=project.id,
        name="Synthetic Historical Sales (6 Months)",
        description="Anonymized synthetic monthly business metrics for demo purposes only.",
        source_type="synthetic_seed",
        is_synthetic=True,
        created_by_user_id=demo_user.id,
    )
    db.add(ds)
    db.flush()

    dv = DatasetVersion(
        organization_id=demo_org.id,
        dataset_id=ds.id,
        version_number=1,
        original_filename="northstar_synthetic_6m.csv",
        detected_format="csv",
        storage_key=ds_key,
        sha256_checksum=hashlib.sha256(csv_bytes).hexdigest(),
        size_bytes=len(csv_bytes),
        row_count=len(df),
        column_count=len(df.columns),
        columns_json=cols_meta,
        preview_rows_json=preview_rows,
        column_mapping_json={"starting_customers": "customers", "reference_price": "price", "variable_cost_per_unit": "variable_cost_per_unit"},
        confirmed=True,
        confirmed_by_user_id=demo_user.id,
        confirmed_at=datetime.now(timezone.utc),
    )
    db.add(dv)
    db.flush()
    ds.latest_version_id = dv.id

    db.add(
        DataQualityReport(
            organization_id=demo_org.id,
            dataset_version_id=dv.id,
            quality_score=profile["quality_score"],
            missing_values_json=profile["missing_values"],
            duplicate_rows=profile["duplicate_rows"],
            outliers_json=profile["outliers"],
            warnings_json=profile["warnings"],
            recommendations_json=profile["recommendations"],
            summary_stats_json=profile["summary_stats"],
            injection_flags_json=profile["injection_flags"],
        )
    )

    # Create published v1 SME Pricing & Growth model
    tpl = get_template("sme_pricing_growth")
    model = SimulationModel(
        organization_id=demo_org.id,
        project_id=project.id,
        name=tpl["name"],
        description=tpl["description"],
        template_key=tpl["template_key"],
        domain=tpl["domain"],
        created_by_user_id=demo_user.id,
    )
    db.add(model)
    db.flush()

    val_report = validate_model_spec(tpl["variables"], tpl["edges"], 12)
    mv = ModelVersion(
        organization_id=demo_org.id,
        model_id=model.id,
        version_number=1,
        status="published",
        notes="Initial validated pricing, elasticity, churn, and unit-economics model.",
        engine_version=ENGINE_VERSION,
        horizon_months=12,
        validation_report_json=val_report,
        limitations_json=tpl["limitations"],
        assumptions_approved=True,
        approved_by_user_id=demo_user.id,
        approved_at=datetime.now(timezone.utc),
        created_by_user_id=demo_user.id,
    )
    db.add(mv)
    db.flush()
    model.active_version_id = mv.id

    base_params: dict[str, float] = {}
    for v in tpl["variables"]:
        if v.get("default_value") is not None:
            base_params[v["variable_key"]] = float(v["default_value"])
        db.add(
            ModelVariable(
                organization_id=demo_org.id,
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
                organization_id=demo_org.id,
                model_version_id=mv.id,
                source_key=e["source_key"],
                target_key=e["target_key"],
                label=e.get("label", ""),
            )
        )

    # Create 4 realistic scenarios & execute real simulation engine runs
    scenario_specs = [
        {
            "name": "Baseline (Hold $120)",
            "description": "Current operating plan with no price increase and steady $9k/mo marketing.",
            "scenario_type": "baseline",
            "is_baseline": True,
            "overrides": {},
            "dists": {},
            "run_types": [("deterministic", 1)],
        },
        {
            "name": "+15% Price Test (Balanced)",
            "description": "Increase price to $138 (+15%) and raise marketing to $11k/mo to defend acquisition.",
            "scenario_type": "optimistic",
            "is_baseline": False,
            "overrides": {"price": 138.0, "marketing_spend_monthly": 11000.0, "price_elasticity": -0.95},
            "dists": {
                "price_elasticity": {"type": "normal", "mean": -0.95, "std": 0.22, "min": -2.5, "max": -0.15},
                "churn_rate_monthly": {"type": "normal", "mean": 0.045, "std": 0.011, "min": 0.01, "max": 0.15},
                "cac_base": {"type": "triangular", "low": 195.0, "mode": 220.0, "high": 275.0},
            },
            "run_types": [("deterministic", 1), ("monte_carlo", 1000), ("sensitivity", 1), ("sweep", 1)],
        },
        {
            "name": "Downside (High Elasticity)",
            "description": "+15% price meets stronger customer pushback (-1.6 elasticity) and elevated churn (6.5%).",
            "scenario_type": "downside",
            "is_baseline": False,
            "overrides": {"price": 138.0, "price_elasticity": -1.6, "churn_rate_monthly": 0.065},
            "dists": {},
            "run_types": [("deterministic", 1)],
        },
        {
            "name": "Stress Test (Macro Shock)",
            "description": "Severe slowdown: +15% price, -2.0 elasticity, +35% CAC, and 8.0% monthly churn.",
            "scenario_type": "stress_test",
            "is_baseline": False,
            "overrides": {"price": 138.0, "price_elasticity": -2.0, "cac_base": 297.0, "churn_rate_monthly": 0.08},
            "dists": {},
            "run_types": [("deterministic", 1)],
        },
    ]

    db.commit()

    baseline_det = None
    for spec in scenario_specs:
        scen = Scenario(
            organization_id=demo_org.id,
            project_id=project.id,
            model_version_id=mv.id,
            dataset_version_id=dv.id,
            name=spec["name"],
            description=spec["description"],
            scenario_type=spec["scenario_type"],
            is_baseline=spec["is_baseline"],
            parameter_overrides_json=spec["overrides"],
            distributions_json=spec["dists"],
            created_by_user_id=demo_user.id,
        )
        db.add(scen)
        db.flush()

        resolved = dict(base_params)
        resolved.update(spec["overrides"])
        if spec["is_baseline"]:
            baseline_det = run_deterministic(resolved, horizon_months=12)

        snap = ScenarioSnapshot(
            organization_id=demo_org.id,
            scenario_id=scen.id,
            model_version_id=mv.id,
            dataset_version_id=dv.id,
            scenario_name=scen.name,
            scenario_type=scen.scenario_type,
            resolved_params_json=resolved,
            parameter_overrides_json=spec["overrides"],
            distributions_json=spec["dists"],
            engine_version=ENGINE_VERSION,
            random_seed=42,
            created_by_user_id=demo_user.id,
        )
        db.add(snap)
        db.flush()

        for rtype, iters in spec["run_types"]:
            run = SimulationRun(
                organization_id=demo_org.id,
                project_id=project.id,
                model_version_id=mv.id,
                scenario_id=scen.id,
                scenario_snapshot_id=snap.id,
                dataset_version_id=dv.id,
                run_type=rtype,
                status="QUEUED",
                iterations=iters,
                random_seed=42,
                engine_version=ENGINE_VERSION,
                config_json={
                    "horizon_months": 12,
                    "sweep_param": "price",
                    "min_value": 95.0,
                    "max_value": 165.0,
                    "steps": 15,
                    "swing_pct": 0.20,
                    "thresholds": {"total_net_profit": 150000.0, "ending_cash": 250000.0},
                },
                estimated_compute_units=round(max(1.0, iters / 250.0), 2),
                created_by_user_id=demo_user.id,
            )
            db.add(run)
            db.flush()
            db.add(UsageRecord(organization_id=demo_org.id, category="run", quantity=1.0, metadata_json={"run_type": rtype}))
            db.commit()
            process_simulation_run(db, run.id)

    # Seed 3 months of synthetic actuals compared to Baseline forecast
    if baseline_det:
        for idx, offset in [(1, 0.97), (2, 1.02), (3, 0.95)]:
            m_pt = baseline_det["monthly_series"][idx - 1]
            db.add(
                ActualRecord(
                    organization_id=demo_org.id,
                    project_id=project.id,
                    month_index=idx,
                    period_label=f"M{idx} (Demo Actual)",
                    actual_revenue=round(m_pt["revenue"] * offset, 2),
                    actual_net_profit=round(m_pt["net_profit"] * offset, 2),
                    actual_customers=round(m_pt["customers"] * (0.99 if offset < 1 else 1.01), 1),
                    notes="Synthetic actual tracking entry for demonstration.",
                )
            )

    db.add(
        Comment(
            organization_id=demo_org.id,
            project_id=project.id,
            target_type="project",
            target_id=project.id,
            body="Price elasticity is our largest sensitivity driver. Suggest confirming with a 2-week A/B cohort test before full rollout. @analyst",
            mentions_json=["analyst"],
            author_user_id=demo_user.id,
        )
    )
    db.add(
        Approval(
            organization_id=demo_org.id,
            project_id=project.id,
            target_type="model_version",
            target_id=mv.id,
            decision="approved",
            rationale="Model equations, unit economics identities, and elasticity ranges reviewed for Q1 scenario planning.",
            decided_by_user_id=demo_user.id,
        )
    )
    db.add(
        Integration(
            organization_id=demo_org.id,
            provider="google_sheets",
            name="Finance Planning Workbook (Demo Placeholder)",
            status="configured",
            config_json={"note": "Planned connector — upload CSV/XLSX in Data Sources for live ingestion."},
        )
    )
    db.add(
        Notification(
            organization_id=demo_org.id,
            user_id=demo_user.id,
            title="Welcome to Northstar Synthetic Demo",
            body="Explore the Scenario Control Room and Future Comparison workspace. All figures are calculated by the real simulation engine.",
            severity="info",
        )
    )
    db.add(
        AuditEvent(
            organization_id=demo_org.id,
            actor_user_id=demo_user.id,
            actor_email=demo_user.email,
            action="demo.tenant_initialized",
            entity_type="organization",
            entity_id=demo_org.id,
            metadata_json={"synthetic": True, "engine_version": ENGINE_VERSION},
        )
    )
    db.commit()
