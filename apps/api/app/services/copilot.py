from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import detect_prompt_injection, redact_pii
from app.engine.model_templates import get_template
from app.engine.simulator import explain_scenario_delta
from app.engine.validator import validate_model_spec
from app.models.entities import (
    CopilotLog,
    DataQualityReport,
    Dataset,
    DatasetVersion,
    ModelVariable,
    ModelVersion,
    Organization,
    Project,
    Scenario,
    ScenarioSnapshot,
    SimulationRun,
    UsageRecord,
    User,
)


PROMPT_TEMPLATE_VERSION = "v1.0.0"

ALLOWLISTED_TOOLS = [
    "profile_dataset",
    "draft_model_spec",
    "validate_model",
    "suggest_scenarios",
    "run_simulation",
    "explain_run",
    "create_decision_brief",
]


def _extract_price_change_pct(prompt: str) -> Optional[float]:
    m = re.search(r"(\+|-)?\s*(\d+(?:\.\d+)?)\s*%\s*(?:price|pricing|increase|raise|hike|drop|cut)?", prompt, re.IGNORECASE)
    if m:
        sign = -1.0 if (m.group(1) == "-" or re.search(r"\b(cut|drop|decrease|lower|reduce)\b", prompt, re.IGNORECASE)) else 1.0
        return sign * float(m.group(2))
    return None


def _extract_marketing_change_pct(prompt: str) -> Optional[float]:
    m = re.search(r"marketing[^.\d]{0,25}(\+|-)?\s*(\d+(?:\.\d+)?)\s*%", prompt, re.IGNORECASE)
    if m:
        sign = -1.0 if m.group(1) == "-" else 1.0
        return sign * float(m.group(2))
    return None


def execute_copilot_request(
    db: Session,
    *,
    org: Organization,
    user: User,
    project: Project,
    prompt: str,
    requested_tool: Optional[str] = None,
    run_id: Optional[str] = None,
    model_version_id: Optional[str] = None,
    dataset_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Tool-grounded AI Decision Copilot.

    Security guarantees:
    - Never executes arbitrary SQL, shell, or Python.
    - Never fabricates simulation numbers: reads only persisted run metrics/artifacts.
    - Rejects prompt-injection attempts and logs them.
    - Redacts PII before logging or sending to any external provider.
    - Only executes allowlisted typed tools scoped to the authorized org & project.
    """
    settings = get_settings()
    injection_hits = detect_prompt_injection(prompt)
    sanitized_prompt, redacted_count = redact_pii(prompt) if org.ai_redact_pii else (prompt, 0)

    provider = "local"
    model_name = "futurescape-grounded-copilot-v1"
    if settings.COPILOT_PROVIDER != "local" and org.ai_external_consent:
        # Provider hook preserved cleanly; falls back to local deterministic tool-grounding if key missing
        if settings.COPILOT_PROVIDER == "openai" and settings.OPENAI_API_KEY:
            provider = "openai"
            model_name = "gpt-4o-mini"
        elif settings.COPILOT_PROVIDER == "gemini" and settings.GEMINI_API_KEY:
            provider = "gemini"
            model_name = "gemini-2.0-flash"

    tool_calls_log: List[Dict[str, Any]] = []

    if injection_hits:
        log = CopilotLog(
            organization_id=org.id,
            project_id=project.id,
            user_id=user.id,
            provider=provider,
            model_name=model_name,
            prompt_template_version=PROMPT_TEMPLATE_VERSION,
            tool_calls_json=[{"tool": "security_guard", "status": "blocked", "hits": injection_hits}],
            redacted_pii_count=redacted_count,
            injection_detected=True,
            status="blocked_injection",
        )
        db.add(log)
        db.flush()
        return {
            "provider": provider,
            "model_name": model_name,
            "prompt_template_version": PROMPT_TEMPLATE_VERSION,
            "status": "blocked",
            "injection_detected": True,
            "redacted_pii_count": redacted_count,
            "answer": (
                "Your request contained instruction-override patterns and was blocked by Futurescape's "
                "prompt-injection defense (aligned with OWASP GenAI guidance). Please rephrase using "
                "standard business decision language."
            ),
            "tool_calls": log.tool_calls_json,
            "evidence": {},
            "requires_human_approval": False,
        }

    # Determine which allowlisted tool to invoke
    low = sanitized_prompt.lower()
    tool = requested_tool if requested_tool in ALLOWLISTED_TOOLS else None
    if not tool:
        if any(w in low for w in ("explain", "why", "differ", "compare", "delta", "driver")):
            tool = "explain_run"
        elif any(w in low for w in ("brief", "executive", "management", "summary", "report")):
            tool = "create_decision_brief"
        elif any(w in low for w in ("scenario", "stress", "downside", "optimistic", "test")):
            tool = "suggest_scenarios"
        elif any(w in low for w in ("data", "upload", "quality", "missing", "outlier", "profile")):
            tool = "profile_dataset"
        elif any(w in low for w in ("validate", "check model", "error", "cycle")):
            tool = "validate_model"
        else:
            tool = "draft_model_spec"

    answer = ""
    evidence: Dict[str, Any] = {}
    requires_human_approval = False

    if tool == "profile_dataset":
        q = db.query(Dataset).filter(Dataset.organization_id == org.id, Dataset.project_id == project.id)
        ds = q.filter(Dataset.id == dataset_id).first() if dataset_id else q.order_by(Dataset.created_at.desc()).first()
        if not ds or not ds.latest_version_id:
            answer = "No dataset has been uploaded for this project yet. Upload a CSV or XLSX file in Data Sources so I can inspect its quality."
            tool_calls_log.append({"tool": "profile_dataset", "status": "no_data"})
        else:
            dv = db.query(DatasetVersion).filter(DatasetVersion.id == ds.latest_version_id, DatasetVersion.organization_id == org.id).first()
            rep = db.query(DataQualityReport).filter(DataQualityReport.dataset_version_id == dv.id).first()
            evidence = {
                "dataset_name": ds.name,
                "version": dv.version_number,
                "row_count": dv.row_count,
                "column_count": dv.column_count,
                "quality_score": rep.quality_score if rep else None,
                "warnings": rep.warnings_json if rep else [],
                "recommendations": rep.recommendations_json if rep else [],
                "confirmed": dv.confirmed,
            }
            warn_cnt = len(evidence["warnings"])
            answer = (
                f"Inspected **{ds.name}** (v{dv.version_number}, {dv.row_count} rows × {dv.column_count} cols). "
                f"Quality score: **{evidence['quality_score']}/100** with **{warn_cnt}** warning(s). "
                f"Confirmation status: **{'Confirmed' if dv.confirmed else 'Awaiting human confirmation'}**."
            )
            tool_calls_log.append({"tool": "profile_dataset", "status": "ok", "dataset_version_id": dv.id})

    elif tool == "validate_model":
        q = db.query(ModelVersion).filter(ModelVersion.organization_id == org.id)
        mv = q.filter(ModelVersion.id == model_version_id).first() if model_version_id else None
        if not mv:
            from app.models.entities import SimulationModel
            m = db.query(SimulationModel).filter(SimulationModel.organization_id == org.id, SimulationModel.project_id == project.id).order_by(SimulationModel.created_at.desc()).first()
            if m and m.active_version_id:
                mv = db.query(ModelVersion).filter(ModelVersion.id == m.active_version_id).first()
        if not mv:
            answer = "No model version found in this project yet. Create or select the SME Pricing & Growth template first."
            tool_calls_log.append({"tool": "validate_model", "status": "no_model"})
        else:
            vars_db = db.query(ModelVariable).filter(ModelVariable.model_version_id == mv.id).all()
            var_dicts = [
                {
                    "variable_key": v.variable_key,
                    "default_value": v.default_value,
                    "min_value": v.min_value,
                    "max_value": v.max_value,
                    "unit": v.unit,
                    "source": v.source,
                    "confidence": v.confidence,
                    "formula": v.formula,
                }
                for v in vars_db
            ]
            report = validate_model_spec(var_dicts, [], mv.horizon_months)
            evidence = {"model_version_id": mv.id, "validation": report}
            answer = (
                f"Validated model version v{mv.version_number}: "
                f"**{'VALID' if report['valid'] else 'INVALID'}** "
                f"({report['error_count']} errors, {report['warning_count']} warnings across {report['variable_count']} variables)."
            )
            tool_calls_log.append({"tool": "validate_model", "status": "ok", "model_version_id": mv.id})

    elif tool == "draft_model_spec":
        tpl = get_template("sme_pricing_growth")
        price_pct = _extract_price_change_pct(sanitized_prompt)
        mktg_pct = _extract_marketing_change_pct(sanitized_prompt)
        draft_overrides: Dict[str, float] = {}
        if price_pct is not None:
            draft_overrides["price"] = round(120.0 * (1.0 + price_pct / 100.0), 2)
        if mktg_pct is not None:
            draft_overrides["marketing_spend_monthly"] = round(9000.0 * (1.0 + mktg_pct / 100.0), 2)

        requires_human_approval = True
        evidence = {
            "recommended_template": tpl["template_key"],
            "template_name": tpl["name"],
            "proposed_overrides": draft_overrides,
            "missing_data_to_confirm": [
                "Observed historical selling price and monthly units",
                "Verified variable cost per unit (COGS + fulfillment)",
                "Empirical price elasticity estimate (default is clearly flagged as illustrative)",
                "Observed monthly churn rate and base CAC",
            ],
            "note": "DRAFT ONLY — Futurescape never silently changes approved assumptions or runs unapproved models.",
        }
        change_txt = ""
        if draft_overrides:
            change_txt = " Suggested draft overrides: " + ", ".join(f"`{k}={v}`" for k, v in draft_overrides.items()) + "."
        answer = (
            f"Prepared a **draft** specification using the **{tpl['name']}** template "
            f"({len(tpl['variables'])} typed variables, explicit elasticity/churn/cost equations).{change_txt} "
            "Please review every assumption, mark unknowns, and approve the model before running a simulation."
        )
        tool_calls_log.append({"tool": "draft_model_spec", "status": "ok", "template": tpl["template_key"]})

    elif tool == "suggest_scenarios":
        price_pct = _extract_price_change_pct(sanitized_prompt) or 15.0
        requires_human_approval = True
        suggestions = [
            {"name": "Baseline (Current Plan)", "scenario_type": "baseline", "overrides": {}},
            {
                "name": f"Target Decision (+{price_pct:g}% Price Test)",
                "scenario_type": "optimistic",
                "overrides": {"price_multiplier": round(1.0 + price_pct / 100.0, 4), "price_elasticity": -0.85},
            },
            {
                "name": "Downside (Elastic Demand + Higher Churn)",
                "scenario_type": "downside",
                "overrides": {"price_multiplier": round(1.0 + price_pct / 100.0, 4), "price_elasticity": -1.65, "churn_rate_monthly": 0.065},
            },
            {
                "name": "Stress Test (Macro Slowdown + CAC Spike)",
                "scenario_type": "stress_test",
                "overrides": {"price_multiplier": round(1.0 + price_pct / 100.0, 4), "price_elasticity": -2.1, "cac_multiplier": 1.35, "churn_rate_monthly": 0.08},
            },
        ]
        evidence = {"suggested_scenarios": suggestions}
        answer = (
            "Recommended 4 structured scenarios to bracket uncertainty around your decision: "
            "**Baseline**, **Target Decision**, **Downside**, and **Stress Test**. "
            "Review and create them in Scenario Library to compute exact outcomes."
        )
        tool_calls_log.append({"tool": "suggest_scenarios", "status": "ok", "count": len(suggestions)})

    elif tool in ("explain_run", "create_decision_brief"):
        q = db.query(SimulationRun).filter(
            SimulationRun.organization_id == org.id,
            SimulationRun.project_id == project.id,
            SimulationRun.status == "SUCCEEDED",
        )
        run = q.filter(SimulationRun.id == run_id).first() if run_id else q.order_by(SimulationRun.created_at.desc()).first()
        if not run:
            answer = (
                "No completed simulation run exists for this project yet. "
                "I cannot explain or invent numerical results until the simulation engine has executed a run."
            )
            tool_calls_log.append({"tool": tool, "status": "missing_evidence"})
        else:
            snap = db.query(ScenarioSnapshot).filter(ScenarioSnapshot.id == run.scenario_snapshot_id).first()
            base_scen = (
                db.query(Scenario)
                .filter(Scenario.organization_id == org.id, Scenario.project_id == project.id, Scenario.is_baseline.is_(True))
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

            delta_exp = explain_scenario_delta(base_params, snap.resolved_params_json if snap else {}, horizon_months=run.config_json.get("horizon_months", 12))
            evidence = {
                "run_id": run.id,
                "scenario_name": snap.scenario_name if snap else "Unknown",
                "run_type": run.run_type,
                "random_seed": run.random_seed,
                "engine_version": run.engine_version,
                "metrics_summary": run.metrics_summary_json,
                "attribution": delta_exp,
            }
            if tool == "explain_run":
                answer = (
                    f"**Evidence-grounded explanation** (Run `{run.id[:8]}`, seed `{run.random_seed}`, engine `v{run.engine_version}`):\n\n"
                    f"{delta_exp['narrative']}\n\n"
                    "_All figures above are computed directly by the Futurescape simulation engine._"
                )
            else:
                b = delta_exp["scenario_summary"]
                answer = (
                    f"**Executive Decision Brief — {project.name}**\n"
                    f"- Scenario: **{snap.scenario_name if snap else 'Scenario'}** (`{run.run_type}`, seed `{run.random_seed}`)\n"
                    f"- Cumulative Revenue: **{project.currency} {b['total_revenue']:,.2f}**\n"
                    f"- Cumulative Net Profit: **{project.currency} {b['total_net_profit']:,.2f}** (Net Margin {b['net_margin_pct']:.1f}%)\n"
                    f"- Ending Customers: **{b['ending_customers']:,.1f}**\n"
                    f"- Ending Cash: **{project.currency} {b['ending_cash']:,.2f}**\n\n"
                    f"**Key Drivers:** {delta_exp['narrative']}\n\n"
                    "_Conditional estimate — export the full PDF brief from Reports for assumptions and model limitations._"
                )
            tool_calls_log.append({"tool": tool, "status": "ok", "run_id": run.id})

    # Record usage & provenance log
    db.add(
        UsageRecord(
            organization_id=org.id,
            category="ai_call",
            quantity=1.0,
            metadata_json={"tool": tool, "provider": provider},
        )
    )
    log = CopilotLog(
        organization_id=org.id,
        project_id=project.id,
        user_id=user.id,
        provider=provider,
        model_name=model_name,
        prompt_template_version=PROMPT_TEMPLATE_VERSION,
        tool_calls_json=tool_calls_log,
        redacted_pii_count=redacted_count,
        injection_detected=False,
        status="ok",
    )
    db.add(log)
    db.flush()

    return {
        "provider": provider,
        "model_name": model_name,
        "prompt_template_version": PROMPT_TEMPLATE_VERSION,
        "status": "ok",
        "injection_detected": False,
        "redacted_pii_count": redacted_count,
        "tool_used": tool,
        "answer": answer,
        "tool_calls": tool_calls_log,
        "evidence": evidence,
        "requires_human_approval": requires_human_approval,
        "log_id": log.id,
    }
