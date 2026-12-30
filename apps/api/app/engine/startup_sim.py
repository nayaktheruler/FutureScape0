"""Genuine mathematical simulation engines for Futurescape Startup Decision Intelligence.

All numerical outputs are calculated explicitly with NumPy (PCG64 seeded PRNG).
LLMs never fabricate simulation numbers.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np


INDUSTRY_PACKS: List[Dict[str, Any]] = [
    {
        "key": "startup",
        "name": "Early-Stage Startup",
        "focus": "Cash runway, burn rate, hiring sustainability, marketing spend, and funding timing.",
        "key_metrics": ["Net Burn", "Cash Runway", "Cash Shortage Prob.", "Growth vs Burn"],
        "defaults": {"available_capital": 300000, "monthly_revenue": 25000, "monthly_expenses": 55000, "monthly_growth_rate": 0.09, "monthly_churn_rate": 0.05},
    },
    {
        "key": "saas",
        "name": "SaaS Company",
        "focus": "MRR/ARR growth, net customer churn, CAC payback, LTV:CAC, and hiring plans.",
        "key_metrics": ["MRR", "ARR", "Net Churn", "CAC Payback"],
        "defaults": {"available_capital": 450000, "monthly_revenue": 68000, "monthly_expenses": 74000, "monthly_growth_rate": 0.07, "monthly_churn_rate": 0.032},
    },
    {
        "key": "ecommerce",
        "name": "E-Commerce Business",
        "focus": "Demand volatility, inventory buffers, product pricing, marketing ROI, and stockout risk.",
        "key_metrics": ["Gross Margin", "Inventory Cover", "Marketing ROI", "Cash Cycle"],
        "defaults": {"available_capital": 180000, "monthly_revenue": 95000, "monthly_expenses": 82000, "monthly_growth_rate": 0.05, "monthly_churn_rate": 0.12},
    },
    {
        "key": "smb",
        "name": "Small Business",
        "focus": "Expense discipline, steady revenue forecasting, operating margin, and cash cushion.",
        "key_metrics": ["Operating Profit", "Cash Buffer", "Fixed Cost Ratio", "Customer Retention"],
        "defaults": {"available_capital": 120000, "monthly_revenue": 54000, "monthly_expenses": 46000, "monthly_growth_rate": 0.025, "monthly_churn_rate": 0.04},
    },
    {
        "key": "manufacturing",
        "name": "Manufacturing Operations",
        "focus": "Production capacity, workforce shifts, unit cost absorption, and supply-chain lead times.",
        "key_metrics": ["Capacity Utilization", "Unit Cost", "Working Capital", "Lead Time Risk"],
        "defaults": {"available_capital": 600000, "monthly_revenue": 220000, "monthly_expenses": 198000, "monthly_growth_rate": 0.02, "monthly_churn_rate": 0.02},
    },
    {
        "key": "agency",
        "name": "Marketing Agency",
        "focus": "Campaign retainer growth, utilization, contractor costs, and client acquisition ROI.",
        "key_metrics": ["Retainer MRR", "Payroll Ratio", "Client Churn", "Net Margin"],
        "defaults": {"available_capital": 150000, "monthly_revenue": 78000, "monthly_expenses": 65000, "monthly_growth_rate": 0.04, "monthly_churn_rate": 0.05},
    },
]


def _run_single_survival_curve(
    available_capital: float,
    monthly_revenue: float,
    monthly_expenses: float,
    monthly_growth_rate: float,
    monthly_churn_rate: float,
    horizon_months: int,
    expense_growth_rate: float = 0.015,
) -> Dict[str, Any]:
    cash = float(available_capital)
    rev = float(monthly_revenue)
    exp = float(monthly_expenses)
    runway_month: Optional[int] = None
    series = []
    for m in range(1, horizon_months + 1):
        net_growth = monthly_growth_rate - monthly_churn_rate
        rev = max(0.0, rev * (1.0 + net_growth))
        exp = max(0.0, exp * (1.0 + expense_growth_rate))
        net_flow = rev - exp
        cash = cash + net_flow
        if cash <= 0 and runway_month is None:
            runway_month = m
        series.append(
            {
                "month": m,
                "label": f"M{m}",
                "revenue": round(rev, 2),
                "expenses": round(exp, 2),
                "net_cash_flow": round(net_flow, 2),
                "burn": round(max(0.0, -net_flow), 2),
                "cash": round(cash, 2),
            }
        )
    initial_burn = max(0.0, monthly_expenses - monthly_revenue)
    static_runway = 999.0 if initial_burn <= 0 else round(available_capital / initial_burn, 1)
    return {
        "series": series,
        "initial_monthly_burn": round(initial_burn, 2),
        "static_runway_months": static_runway,
        "projected_runway_month": runway_month,
        "ending_cash": round(cash, 2),
        "cash_shortage": runway_month is not None,
    }


def run_survival_simulation(
    *,
    available_capital: float,
    monthly_revenue: float,
    operating_costs: float,
    marketing_spend: float,
    salaries_monthly: float,
    other_obligations: float = 0.0,
    monthly_growth_rate: float = 0.06,
    monthly_churn_rate: float = 0.04,
    expense_growth_rate: float = 0.015,
    horizon_months: int = 18,
    iterations: int = 1000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Startup Survival Simulator with seeded Monte Carlo cash shortage probability & spending strategies."""
    horizon_months = max(3, min(60, int(horizon_months)))
    iterations = max(100, min(10000, int(iterations)))
    total_expenses = max(0.0, operating_costs + marketing_spend + salaries_monthly + other_obligations)

    base = _run_single_survival_curve(
        available_capital, monthly_revenue, total_expenses, monthly_growth_rate, monthly_churn_rate, horizon_months, expense_growth_rate
    )

    # Monte Carlo uncertainty on growth, churn, and expenses
    rng = np.random.Generator(np.random.PCG64(seed))
    g_samples = np.clip(rng.normal(monthly_growth_rate, 0.025, iterations), -0.20, 0.40)
    c_samples = np.clip(rng.normal(monthly_churn_rate, 0.015, iterations), 0.0, 0.35)
    e_mult = np.clip(rng.normal(1.0, 0.08, iterations), 0.75, 1.35)

    cash_mat = np.zeros((iterations, horizon_months), dtype=float)
    rev_vec = np.full(iterations, float(monthly_revenue))
    exp_vec = np.full(iterations, float(total_expenses)) * e_mult
    cash_vec = np.full(iterations, float(available_capital))
    shortage_flags = np.zeros(iterations, dtype=bool)
    first_shortage_month = np.full(iterations, horizon_months + 1, dtype=float)

    for m in range(horizon_months):
        rev_vec = np.maximum(0.0, rev_vec * (1.0 + g_samples - c_samples))
        exp_vec = np.maximum(0.0, exp_vec * (1.0 + expense_growth_rate))
        cash_vec = cash_vec + (rev_vec - exp_vec)
        cash_mat[:, m] = cash_vec
        newly_out = (cash_vec <= 0.0) & (~shortage_flags)
        first_shortage_month[newly_out] = m + 1
        shortage_flags |= cash_vec <= 0.0

    shortage_prob = float(np.mean(shortage_flags))
    bands = []
    for m in range(horizon_months):
        col = cash_mat[:, m]
        bands.append(
            {
                "month": m + 1,
                "label": f"M{m + 1}",
                "p10_cash": round(float(np.percentile(col, 10)), 2),
                "p50_cash": round(float(np.percentile(col, 50)), 2),
                "p90_cash": round(float(np.percentile(col, 90)), 2),
            }
        )

    # Compare alternative spending strategies
    strategies = [
        {"name": "Current Plan", "exp_mult": 1.0, "growth_delta": 0.0, "description": "Maintain current burn and growth trajectory."},
        {"name": "Lean Survival (-20% Spend)", "exp_mult": 0.80, "growth_delta": -0.015, "description": "Reduce non-core opex and marketing by 20%."},
        {"name": "Balanced Efficiency (-10% Spend)", "exp_mult": 0.90, "growth_delta": -0.005, "description": "Trim 10% waste while protecting growth engine."},
        {"name": "Aggressive Growth (+20% Marketing)", "exp_mult": 1.0 + (0.20 * marketing_spend / max(1.0, total_expenses)), "growth_delta": 0.025, "description": "Reinvest extra marketing budget for faster revenue ramp."},
    ]
    strategy_results = []
    for st in strategies:
        r = _run_single_survival_curve(
            available_capital,
            monthly_revenue,
            total_expenses * st["exp_mult"],
            monthly_growth_rate + st["growth_delta"],
            monthly_churn_rate,
            horizon_months,
            expense_growth_rate,
        )
        strategy_results.append(
            {
                "name": st["name"],
                "description": st["description"],
                "monthly_burn": r["initial_monthly_burn"],
                "static_runway_months": r["static_runway_months"],
                "projected_runway_month": r["projected_runway_month"],
                "ending_cash": r["ending_cash"],
                "cash_shortage": r["cash_shortage"],
            }
        )

    return {
        "seed": seed,
        "iterations": iterations,
        "horizon_months": horizon_months,
        "total_monthly_expenses": round(total_expenses, 2),
        "baseline": base,
        "cash_shortage_probability": round(shortage_prob, 4),
        "runway_p10_months": round(float(np.percentile(first_shortage_month, 10)), 1),
        "runway_p50_months": round(float(np.percentile(first_shortage_month, 50)), 1),
        "runway_p90_months": round(float(np.percentile(first_shortage_month, 90)), 1),
        "ending_cash_p10": round(float(np.percentile(cash_mat[:, -1], 10)), 2),
        "ending_cash_p50": round(float(np.percentile(cash_mat[:, -1], 50)), 2),
        "ending_cash_p90": round(float(np.percentile(cash_mat[:, -1], 90)), 2),
        "monthly_bands": bands,
        "strategies": strategy_results,
        "disclaimer": "Conditional simulation estimates computed via NumPy PCG64 from your assumptions — not guaranteed financial outcomes.",
    }


def run_hiring_simulation(
    *,
    available_capital: float,
    monthly_revenue: float,
    current_expenses: float,
    monthly_growth_rate: float,
    hires_count: int = 2,
    avg_annual_salary: float = 72000.0,
    benefits_pct: float = 0.22,
    recruiting_fee_per_hire: float = 5000.0,
    onboarding_cost_per_hire: float = 3500.0,
    ramp_months: int = 3,
    expected_monthly_rev_per_hire: float = 9500.0,
    horizon_months: int = 18,
) -> Dict[str, Any]:
    """Compare hiring 0, N, and 2N employees including benefits, recruiting, onboarding, and productivity ramp."""
    horizon_months = max(6, min(48, int(horizon_months)))
    hires_count = max(1, min(50, int(hires_count)))
    monthly_loaded_cost = (avg_annual_salary / 12.0) * (1.0 + benefits_pct)
    upfront_per_hire = recruiting_fee_per_hire + onboarding_cost_per_hire

    scenarios = []
    for n in [0, hires_count, hires_count * 2]:
        cash = float(available_capital) - (n * upfront_per_hire)
        rev = float(monthly_revenue)
        runway_hit: Optional[int] = None
        series = []
        total_profit = -(n * upfront_per_hire)
        for m in range(1, horizon_months + 1):
            ramp_factor = min(1.0, m / max(1, ramp_months))
            added_rev = n * expected_monthly_rev_per_hire * ramp_factor
            added_cost = n * monthly_loaded_cost
            rev = max(0.0, rev * (1.0 + monthly_growth_rate))
            total_rev = rev + added_rev
            total_exp = current_expenses + added_cost
            net = total_rev - total_exp
            cash += net
            total_profit += net
            if cash <= 0 and runway_hit is None:
                runway_hit = m
            series.append({"month": m, "label": f"M{m}", "cash": round(cash, 2), "net_flow": round(net, 2), "revenue": round(total_rev, 2)})

        scenarios.append(
            {
                "label": "No New Hires (Baseline)" if n == 0 else f"Hire +{n} Employees",
                "hires_count": n,
                "upfront_cost": round(n * upfront_per_hire, 2),
                "added_monthly_payroll": round(n * monthly_loaded_cost, 2),
                "ending_cash": round(cash, 2),
                "cumulative_profit": round(total_profit, 2),
                "cash_shortage_month": runway_hit,
                "sustainable": runway_hit is None,
                "series": series,
            }
        )

    return {
        "monthly_loaded_cost_per_hire": round(monthly_loaded_cost, 2),
        "upfront_cost_per_hire": round(upfront_per_hire, 2),
        "scenarios": scenarios,
    }


def run_what_if_grid(
    *,
    available_capital: float,
    monthly_revenue: float,
    monthly_expenses: float,
    marketing_spend: float,
    monthly_growth_rate: float,
    monthly_churn_rate: float,
    horizon_months: int = 12,
    mktg_multipliers: Optional[List[float]] = None,
    price_multipliers: Optional[List[float]] = None,
    expense_multipliers: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """Evaluate 100+ parameter combinations (5 x 5 x 5 = 125) and rank optimal strategies."""
    m_vals = mktg_multipliers or [0.7, 0.85, 1.0, 1.2, 1.4]
    p_vals = price_multipliers or [0.9, 0.95, 1.0, 1.1, 1.2]
    e_vals = expense_multipliers or [0.8, 0.9, 1.0, 1.1, 1.2]

    combos = []
    for mm in m_vals:
        for pm in p_vals:
            for em in e_vals:
                non_mktg = max(0.0, monthly_expenses - marketing_spend)
                adj_exp = non_mktg * em + marketing_spend * mm
                adj_rev = monthly_revenue * pm * (pm ** -0.95)  # mild elasticity
                mktg_boost = (mm - 1.0) * 0.04
                res = _run_single_survival_curve(
                    available_capital,
                    adj_rev,
                    adj_exp,
                    monthly_growth_rate + mktg_boost,
                    monthly_churn_rate + max(0.0, (pm - 1.0) * 0.06),
                    horizon_months,
                    0.01,
                )
                combos.append(
                    {
                        "marketing_mult": mm,
                        "price_mult": pm,
                        "expense_mult": em,
                        "ending_cash": res["ending_cash"],
                        "initial_burn": res["initial_monthly_burn"],
                        "cash_shortage": res["cash_shortage"],
                        "projected_runway_month": res["projected_runway_month"],
                    }
                )

    combos.sort(key=lambda c: c["ending_cash"], reverse=True)
    return {
        "total_combinations": len(combos),
        "horizon_months": horizon_months,
        "best_combinations": combos[:10],
        "worst_combinations": combos[-5:],
        "profitable_count": sum(1 for c in combos if not c["cash_shortage"]),
    }


def evaluate_risk_warnings(profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Generate real threshold-based risk alerts strictly from persisted company metrics."""
    alerts: List[Dict[str, Any]] = []
    cap = float(profile.get("available_capital", 0.0))
    rev = float(profile.get("monthly_revenue", 0.0))
    exp = float(profile.get("monthly_expenses", 0.0))
    churn = float(profile.get("monthly_churn_rate", 0.0))
    growth = float(profile.get("monthly_growth_rate", 0.0))
    burn = max(0.0, exp - rev)
    runway = 999.0 if burn <= 0 else cap / burn

    if runway < 6.0:
        alerts.append(
            {
                "category": "runway",
                "severity": "critical",
                "metric_name": "cash_runway_months",
                "current_value": round(runway, 1),
                "threshold_value": 6.0,
                "title": f"Critical cash runway ({runway:.1f} months)",
                "explanation": f"At current net burn of ${burn:,.0f}/mo and available capital of ${cap:,.0f}, cash reaches zero in {runway:.1f} months.",
                "supporting_data": {"available_capital": cap, "monthly_burn": burn},
            }
        )
    elif runway < 12.0:
        alerts.append(
            {
                "category": "runway",
                "severity": "high",
                "metric_name": "cash_runway_months",
                "current_value": round(runway, 1),
                "threshold_value": 12.0,
                "title": f"Tight cash runway ({runway:.1f} months)",
                "explanation": "Runway is under 12 months. Begin spending efficiency review or fundraising preparation.",
                "supporting_data": {"available_capital": cap, "monthly_burn": burn},
            }
        )

    if rev > 0 and exp / rev > 1.5:
        alerts.append(
            {
                "category": "burn",
                "severity": "high",
                "metric_name": "expense_to_revenue_ratio",
                "current_value": round(exp / rev, 2),
                "threshold_value": 1.5,
                "title": f"Elevated burn multiple ({exp / rev:.2f}x expenses/revenue)",
                "explanation": f"Monthly expenses (${exp:,.0f}) exceed 1.5× monthly revenue (${rev:,.0f}).",
                "supporting_data": {"monthly_expenses": exp, "monthly_revenue": rev},
            }
        )

    if churn > 0.06:
        alerts.append(
            {
                "category": "churn",
                "severity": "medium" if churn < 0.10 else "high",
                "metric_name": "monthly_churn_rate",
                "current_value": round(churn * 100, 2),
                "threshold_value": 6.0,
                "title": f"High monthly customer churn ({churn * 100:.1f}%)",
                "explanation": "Churn above 6%/mo compounds rapidly and erodes acquisition ROI.",
                "supporting_data": {"monthly_churn_rate": churn},
            }
        )

    if growth < churn:
        alerts.append(
            {
                "category": "revenue",
                "severity": "high",
                "metric_name": "net_growth_rate",
                "current_value": round((growth - churn) * 100, 2),
                "threshold_value": 0.0,
                "title": "Negative net customer/revenue growth",
                "explanation": f"Churn ({churn * 100:.1f}%) exceeds growth ({growth * 100:.1f}%), shrinking revenue base over time.",
                "supporting_data": {"growth": growth, "churn": churn},
            }
        )

    return alerts


def calculate_tam_sam_som(
    total_accounts: float,
    serviceable_pct: float,
    obtainable_share_pct: float,
    annual_arpu: float,
) -> Dict[str, float]:
    tam = max(0.0, total_accounts * annual_arpu)
    sam = tam * max(0.0, min(100.0, serviceable_pct)) / 100.0
    som = sam * max(0.0, min(100.0, obtainable_share_pct)) / 100.0
    return {"tam": round(tam, 2), "sam": round(sam, 2), "som": round(som, 2)}
