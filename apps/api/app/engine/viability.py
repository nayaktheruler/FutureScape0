"""AI Business Viability & Financial Evaluation Engine.

Calculates explicit financial metrics, classifies missing essential data,
runs seeded Monte Carlo scenarios (Optimistic / Baseline / Pessimistic),
and produces one of four honest assessments:
  PROMISING | PROMISING WITH RISKS | HIGH RISK | INSUFFICIENT EVIDENCE
"""
from __future__ import annotations

import io
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.security import detect_prompt_injection


def extract_document_text(filename: str, content: bytes) -> Tuple[str, List[str]]:
    """Extract readable text from uploaded PDF/CSV/XLSX while flagging prompt-injection patterns."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    text = ""
    if ext == "pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        chunks = []
        for page in reader.pages[:25]:
            chunks.append(page.extract_text() or "")
        text = "\n".join(chunks).strip()
    elif ext == "csv":
        try:
            text = content.decode("utf-8-sig")[:15000]
        except UnicodeDecodeError:
            text = content.decode("latin-1", errors="ignore")[:15000]
    elif ext == "xlsx":
        import pandas as pd
        df = pd.read_excel(io.BytesIO(content), engine="openpyxl", nrows=200)
        text = f"XLSX dataset: {len(df)} preview rows, columns: {', '.join(str(c) for c in df.columns)}.\n" + df.head(10).to_string()

    flags = detect_prompt_injection(text)
    return text[:20000], flags


def infer_business_profile_from_text(description: str) -> Dict[str, str]:
    """Best-effort keyword classification; explicitly leaves uncertain fields as 'Unknown'."""
    low = (description or "").lower()
    industry = "Unknown"
    if any(k in low for k in ("saas", "software", "cloud", "subscription platform", "b2b app")):
        industry = "SaaS / Software"
    elif any(k in low for k in ("ecommerce", "e-commerce", "shopify", "online store", "d2c", "marketplace")):
        industry = "E-Commerce / Retail"
    elif any(k in low for k in ("fintech", "payments", "lending", "upi", "banking", "insurance")):
        industry = "Fintech"
    elif any(k in low for k in ("health", "clinic", "medtech", "pharma", "hospital", "telemedicine")):
        industry = "Healthcare"
    elif any(k in low for k in ("edtech", "learning", "course", "school", "tutor")):
        industry = "EdTech"
    elif any(k in low for k in ("factory", "manufacturing", "supply chain", "logistics")):
        industry = "Manufacturing / Logistics"
    elif any(k in low for k in ("agency", "consulting", "marketing service")):
        industry = "Services / Agency"

    model = "Unknown"
    if any(k in low for k in ("subscription", "mrr", "arr", "recurring", "monthly fee")):
        model = "Subscription"
    elif any(k in low for k in ("marketplace", "commission", "take rate")):
        model = "Marketplace"
    elif any(k in low for k in ("direct to consumer", "d2c", "retail", "per unit")):
        model = "Product / D2C"
    elif any(k in low for k in ("retainer", "project fee", "consulting")):
        model = "Services / Retainer"

    geo = "Unknown"
    if any(k in low for k in ("india", "inr", "mumbai", "bangalore", "bengaluru", "delhi", "nse", "bse")):
        geo = "India"
    elif any(k in low for k in ("usa", "united states", "us market")):
        geo = "United States"
    elif any(k in low for k in ("europe", "eu", "uk", "london")):
        geo = "Europe / UK"
    elif "global" in low:
        geo = "Global"

    segment = "Unknown"
    if any(k in low for k in ("enterprise", "b2b", "sme", "smb", "businesses", "startups")):
        segment = "B2B / Businesses"
    elif any(k in low for k in ("consumer", "b2c", "students", "families", "retail shoppers")):
        segment = "B2C / Consumers"

    stage = "Unknown"
    if any(k in low for k in ("idea", "pre-seed", "prototype", "concept", "pre-revenue")):
        stage = "Idea / Pre-Seed"
    elif any(k in low for k in ("mvp", "early traction", "seed", "beta")):
        stage = "Seed / Early Traction"
    elif any(k in low for k in ("growth", "series a", "scaling", "profitable")):
        stage = "Growth / Scaling"

    return {
        "industry": industry,
        "business_model": model,
        "geography": geo,
        "customer_segment": segment,
        "stage": stage,
    }


def evaluate_business_viability(
    inputs: Dict[str, Any],
    description: str = "",
    horizon_months: int = 18,
    iterations: int = 1000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Compute transparent financial metrics, scenario bands, and viability verdict."""
    def _num(key: str) -> Optional[float]:
        v = inputs.get(key)
        if v is None or v == "":
            return None
        try:
            f = float(v)
            return None if math.isnan(f) or math.isinf(f) else f
        except (TypeError, ValueError):
            return None

    capital = _num("available_capital")
    monthly_rev = _num("monthly_revenue")
    fixed_cost = _num("monthly_fixed_costs")
    var_cost_pct = _num("variable_cost_pct")  # 0..100
    marketing = _num("monthly_marketing")
    growth_pct = _num("monthly_growth_pct")
    churn_pct = _num("monthly_churn_pct")
    cac = _num("cac")
    arpu = _num("arpu")
    total_accounts = _num("tam_accounts")
    sam_pct = _num("sam_pct")

    missing: List[str] = []
    if capital is None:
        missing.append("Available capital / funding")
    if monthly_rev is None:
        missing.append("Current or expected monthly revenue")
    if fixed_cost is None:
        missing.append("Monthly fixed operating costs")
    if growth_pct is None:
        missing.append("Expected monthly growth rate (%)")
    if churn_pct is None:
        missing.append("Expected monthly churn rate (%)")

    if len(missing) >= 3 or capital is None or monthly_rev is None or fixed_cost is None:
        return {
            "viability_score": None,
            "assessment_label": "INSUFFICIENT EVIDENCE",
            "confidence_level": "low",
            "metrics": {},
            "scenarios": {},
            "strengths": [],
            "weaknesses": [],
            "risks": ["Insufficient financial inputs to compute credible projections or risk exposure."],
            "missing_info": missing,
            "next_steps": [
                "Provide available capital, monthly revenue (or conservative launch target), and fixed operating costs.",
                "Upload a historical sales CSV/XLSX or financial statement PDF if available.",
            ],
            "disclaimer": "Futurescape does not invent missing financial data. Add the required inputs above to run a quantitative assessment.",
        }

    var_frac = max(0.0, min(0.95, (var_cost_pct if var_cost_pct is not None else 25.0) / 100.0))
    mktg = max(0.0, marketing or 0.0)
    growth = max(-0.5, min(0.5, (growth_pct if growth_pct is not None else 5.0) / 100.0))
    churn = max(0.0, min(0.5, (churn_pct if churn_pct is not None else 4.0) / 100.0))

    gross_profit = monthly_rev * (1.0 - var_frac)
    gross_margin_pct = ((1.0 - var_frac) * 100.0)
    total_expenses = fixed_cost + mktg + (monthly_rev * var_frac)
    net_monthly = monthly_rev - total_expenses
    net_margin_pct = (net_monthly / monthly_rev * 100.0) if monthly_rev > 0 else None
    monthly_burn = max(0.0, -net_monthly)
    runway_months = 999.0 if monthly_burn <= 0 else round(capital / monthly_burn, 1)
    breakeven_rev = (fixed_cost + mktg) / max(0.05, 1.0 - var_frac)

    ltv = None
    ltv_cac = None
    payback_months = None
    if arpu is not None and arpu > 0 and churn > 0:
        ltv = (arpu * (1.0 - var_frac)) / churn
        if cac is not None and cac > 0:
            ltv_cac = ltv / cac
            payback_months = cac / max(1.0, arpu * (1.0 - var_frac))

    tam = (total_accounts * (arpu * 12.0)) if (total_accounts and arpu) else None
    sam = (tam * (sam_pct / 100.0)) if (tam is not None and sam_pct is not None) else None

    # Scenario simulations (Optimistic / Baseline / Pessimistic)
    def _project(g_delta: float, c_delta: float, exp_mult: float) -> Dict[str, Any]:
        cash = capital
        rev = monthly_rev
        be_month = None
        shortage_month = None
        series = []
        for m in range(1, horizon_months + 1):
            rev = max(0.0, rev * (1.0 + growth + g_delta - max(0.0, churn + c_delta)))
            exp = (fixed_cost + mktg) * exp_mult + rev * var_frac
            nf = rev - exp
            cash += nf
            if nf >= 0 and be_month is None:
                be_month = m
            if cash <= 0 and shortage_month is None:
                shortage_month = m
            series.append({"month": m, "label": f"M{m}", "revenue": round(rev, 2), "net_flow": round(nf, 2), "cash": round(cash, 2)})
        return {"ending_cash": round(cash, 2), "ending_revenue": round(rev, 2), "breakeven_month": be_month, "shortage_month": shortage_month, "series": series}

    sc_base = _project(0.0, 0.0, 1.0)
    sc_opt = _project(0.03, -0.01, 0.95)
    sc_pess = _project(-0.03, 0.02, 1.12)

    # Seeded Monte Carlo cash-shortage probability
    rng = np.random.Generator(np.random.PCG64(seed))
    g_s = np.clip(rng.normal(growth, 0.025, iterations), -0.3, 0.5)
    c_s = np.clip(rng.normal(churn, 0.015, iterations), 0.0, 0.4)
    e_s = np.clip(rng.normal(1.0, 0.08, iterations), 0.75, 1.35)
    cash_v = np.full(iterations, capital)
    rev_v = np.full(iterations, monthly_rev)
    out_flag = np.zeros(iterations, dtype=bool)
    for _ in range(horizon_months):
        rev_v = np.maximum(0.0, rev_v * (1.0 + g_s - c_s))
        exp_v = (fixed_cost + mktg) * e_s + rev_v * var_frac
        cash_v = cash_v + (rev_v - exp_v)
        out_flag |= cash_v <= 0.0
    shortage_prob = float(np.mean(out_flag))

    roi_18m = ((sc_base["ending_cash"] - capital) / max(1.0, capital)) * 100.0
    funding_needed = max(0.0, -min(0.0, min(pt["cash"] for pt in sc_pess["series"])))

    # Transparent rule-based viability scoring (0–100)
    score = 50.0
    strengths: List[str] = []
    weaknesses: List[str] = []
    risks: List[str] = []

    if runway_months >= 18:
        score += 18
        strengths.append(f"Strong cash cushion ({'Cash Positive' if runway_months >= 999 else f'{runway_months} months runway'}).")
    elif runway_months >= 12:
        score += 8
    elif runway_months < 6:
        score -= 22
        weaknesses.append(f"Critical cash runway ({runway_months} months).")
        risks.append("High risk of insolvency within 6 months without revenue lift or bridge funding.")
    else:
        score -= 10
        risks.append(f"Runway ({runway_months} months) below 12-month safety benchmark.")

    if gross_margin_pct >= 65:
        score += 12
        strengths.append(f"Healthy gross margin ({gross_margin_pct:.1f}%).")
    elif gross_margin_pct < 35:
        score -= 12
        weaknesses.append(f"Compressed gross margin ({gross_margin_pct:.1f}%).")

    if growth - churn > 0.03:
        score += 14
        strengths.append(f"Positive net compounding rate (+{(growth - churn) * 100:.1f}%/mo).")
    elif growth <= churn:
        score -= 18
        weaknesses.append("Churn equals or exceeds growth rate (shrinking revenue base).")

    if shortage_prob > 0.40:
        score -= 18
        risks.append(f"Monte Carlo ({iterations} runs) indicates {shortage_prob * 100:.1f}% probability of cash shortage within {horizon_months} months.")
    elif shortage_prob < 0.10:
        score += 10
        strengths.append(f"Low simulated cash-shortage risk ({shortage_prob * 100:.1f}%).")

    if ltv_cac is not None:
        if ltv_cac >= 3.0:
            score += 8
            strengths.append(f"Unit economics LTV:CAC ratio of {ltv_cac:.2f}x meets >=3x benchmark.")
        elif ltv_cac < 1.5:
            score -= 10
            weaknesses.append(f"Weak LTV:CAC ratio ({ltv_cac:.2f}x).")

    score = round(max(0.0, min(100.0, score)), 1)
    if score >= 70 and shortage_prob < 0.25:
        label = "PROMISING"
    elif score >= 45:
        label = "PROMISING WITH RISKS"
    else:
        label = "HIGH RISK"

    confidence = "high" if len(missing) == 0 and cac is not None and arpu is not None else "medium"
    next_steps = [
        "Validate growth and churn assumptions against at least 6 months of cohort actuals.",
        "Collect verified competitor pricing & market reports in Research Sources.",
    ]
    if funding_needed > 0:
        next_steps.append(f"Pessimistic scenario suggests preparing ~{funding_needed:,.0f} contingency liquidity buffer.")

    return {
        "viability_score": score,
        "assessment_label": label,
        "confidence_level": confidence,
        "methodology": "Weighted deterministic unit-economics & runway rule score adjusted by seeded PCG64 Monte Carlo cash-shortage probability (0–100). Not a guarantee or investment advice.",
        "metrics": {
            "gross_margin_pct": round(gross_margin_pct, 2),
            "net_margin_pct": round(net_margin_pct, 2) if net_margin_pct is not None else None,
            "monthly_burn": round(monthly_burn, 2),
            "runway_months": runway_months,
            "breakeven_monthly_revenue": round(breakeven_rev, 2),
            "ltv": round(ltv, 2) if ltv is not None else None,
            "cac": round(cac, 2) if cac is not None else None,
            "ltv_cac_ratio": round(ltv_cac, 2) if ltv_cac is not None else None,
            "payback_months": round(payback_months, 1) if payback_months is not None else None,
            "roi_pct": round(roi_18m, 2),
            "funding_needed_pessimistic": round(funding_needed, 2),
            "cash_shortage_probability": round(shortage_prob, 4),
            "tam": round(tam, 2) if tam is not None else None,
            "sam": round(sam, 2) if sam is not None else None,
        },
        "scenarios": {
            "horizon_months": horizon_months,
            "seed": seed,
            "iterations": iterations,
            "optimistic": sc_opt,
            "baseline": sc_base,
            "pessimistic": sc_pess,
        },
        "strengths": strengths,
        "weaknesses": weaknesses,
        "risks": risks,
        "missing_info": missing,
        "next_steps": next_steps,
        "disclaimer": "Assessment is computed from user-provided assumptions and explicit formulas. Labelled as decision support, not a guaranteed outcome.",
    }


def generate_viability_pdf(analysis: Dict[str, Any], sources: List[Dict[str, Any]]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.6 * inch, rightMargin=0.6 * inch, topMargin=0.6 * inch, bottomMargin=0.6 * inch)
    styles = getSampleStyleSheet()
    title_st = ParagraphStyle("VT", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#141133"), spaceAfter=4)
    h2_st = ParagraphStyle("VH", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#4c1d95"), spaceBefore=10, spaceAfter=4)
    body_st = ParagraphStyle("VB", parent=styles["Normal"], fontSize=9, leading=13, textColor=colors.HexColor("#1e293b"))

    story: List[Any] = [
        Paragraph("FUTURESCAPE — BUSINESS VIABILITY REPORT", title_st),
        Paragraph(f"<b>{analysis.get('title', '')}</b> | Verdict: <b>{analysis.get('assessment_label', '')}</b> | Score: {analysis.get('viability_score', 'N/A')} | {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", body_st),
        Spacer(1, 8),
        Paragraph("Business Profile", h2_st),
        Paragraph(f"Industry: {analysis.get('industry')} | Model: {analysis.get('business_model')} | Market: {analysis.get('geography')} | Stage: {analysis.get('stage')}", body_st),
        Paragraph(analysis.get("description") or "", body_st),
    ]

    m = analysis.get("metrics") or {}
    if m:
        story.append(Paragraph("Financial Viability Metrics", h2_st))
        rows = [["Metric", "Computed Value"]]
        for k, v in m.items():
            rows.append([k, "Unavailable" if v is None else f"{v}"])
        tbl = Table(rows, colWidths=[3.3 * inch, 3.7 * inch])
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4c1d95")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(tbl)

    for heading, key in [("Strengths", "strengths"), ("Weaknesses", "weaknesses"), ("Key Risks", "risks"), ("Next Validation Steps", "next_steps")]:
        items = analysis.get(key) or []
        if items:
            story.append(Paragraph(heading, h2_st))
            for it in items:
                story.append(Paragraph(f"• {it}", body_st))

    if sources:
        story.append(Paragraph("Research Sources & Evidence", h2_st))
        for s in sources:
            story.append(Paragraph(f"• [{s.get('evidence_type')}] <b>{s.get('source_name')}</b> ({s.get('retrieved_date')}): {s.get('finding')} {s.get('source_url')}", body_st))

    story.append(Spacer(1, 10))
    story.append(Paragraph("Limitations: Assessment outputs are conditional estimates based on explicit rules, formulas, and user-provided data. Not investment advice or a guaranteed outcome.", body_st))
    doc.build(story)
    return buf.getvalue()
