from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np


ENGINE_VERSION = "1.0.0"

DEFAULT_SME_PARAMS: Dict[str, float] = {
    "starting_customers": 420.0,
    "reference_price": 120.0,
    "starting_cash": 250000.0,
    "price": 120.0,
    "price_elasticity": -1.15,
    "variable_cost_per_unit": 38.0,
    "fixed_cost_monthly": 24000.0,
    "marketing_spend_monthly": 9000.0,
    "cac_base": 220.0,
    "organic_leads_monthly": 14.0,
    "conversion_multiplier": 1.0,
    "churn_rate_monthly": 0.045,
    "churn_price_sensitivity": 0.08,
    "units_per_customer": 1.25,
    "monthly_price_growth": 0.0,
}

METRIC_METADATA: Dict[str, Dict[str, str]] = {
    "total_revenue": {"label": "Cumulative Revenue", "unit": "currency"},
    "total_net_profit": {"label": "Cumulative Net Profit", "unit": "currency"},
    "total_gross_profit": {"label": "Cumulative Gross Profit", "unit": "currency"},
    "gross_margin_pct": {"label": "Gross Margin", "unit": "%"},
    "net_margin_pct": {"label": "Net Margin", "unit": "%"},
    "ending_customers": {"label": "Ending Active Customers", "unit": "customers"},
    "ending_cash": {"label": "Ending Cash Balance", "unit": "currency"},
    "avg_monthly_profit": {"label": "Avg Monthly Net Profit", "unit": "currency/mo"},
    "runway_months": {"label": "Cash Runway", "unit": "months"},
}


def validate_sim_params(params: Dict[str, float], horizon_months: int) -> List[str]:
    issues: List[str] = []
    if horizon_months < 1 or horizon_months > 120:
        issues.append("Horizon must be between 1 and 120 months.")
    if params.get("price", 0) <= 0:
        issues.append("price must be > 0.")
    if params.get("reference_price", 0) <= 0:
        issues.append("reference_price must be > 0.")
    if params.get("cac_base", 0) <= 0:
        issues.append("cac_base must be > 0.")
    if params.get("starting_customers", -1) < 0:
        issues.append("starting_customers cannot be negative.")
    if params.get("variable_cost_per_unit", -1) < 0:
        issues.append("variable_cost_per_unit cannot be negative.")
    if params.get("fixed_cost_monthly", -1) < 0:
        issues.append("fixed_cost_monthly cannot be negative.")
    if params.get("marketing_spend_monthly", -1) < 0:
        issues.append("marketing_spend_monthly cannot be negative.")
    churn = params.get("churn_rate_monthly", 0)
    if churn < 0 or churn > 0.95:
        issues.append("churn_rate_monthly must be between 0 and 0.95.")
    if params.get("price_elasticity", 0) > 0:
        issues.append("price_elasticity should be <= 0 (higher price reduces or holds demand).")
    return issues


def _merge_params(raw: Dict[str, Any]) -> Dict[str, float]:
    out = dict(DEFAULT_SME_PARAMS)
    for k, v in raw.items():
        if v is not None:
            try:
                out[k] = float(v)
            except (TypeError, ValueError):
                continue
    return out


def run_deterministic(
    raw_params: Dict[str, Any],
    horizon_months: int = 12,
    constraints: Optional[Dict[str, Any]] = None,
    events: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Execute the explicit deterministic SME Pricing & Growth monthly simulation."""
    params = _merge_params(raw_params)
    issues = validate_sim_params(params, horizon_months)
    if issues:
        raise ValueError("Invalid simulation parameters: " + "; ".join(issues))

    constraints = constraints or {}
    events = events or []
    capacity_limit = constraints.get("capacity_limit")

    customers = params["starting_customers"]
    cash = params["starting_cash"]
    ref_price = params["reference_price"]
    total_revenue = 0.0
    total_variable_cost = 0.0
    total_gross_profit = 0.0
    total_operating_cost = 0.0
    total_net_profit = 0.0
    total_new_customers = 0.0
    total_churned = 0.0

    monthly_series: List[Dict[str, Any]] = []

    for t in range(1, horizon_months + 1):
        # Apply optional time-dependent events (e.g., {"month": 4, "param": "marketing_spend_monthly", "value": 15000})
        step_params = dict(params)
        for ev in events:
            if int(ev.get("month", -1)) == t or (int(ev.get("start_month", 999)) <= t <= int(ev.get("end_month", -1))):
                p_name = ev.get("param")
                if p_name in step_params and "value" in ev:
                    step_params[p_name] = float(ev["value"])
                elif p_name in step_params and "multiplier" in ev:
                    step_params[p_name] = step_params[p_name] * float(ev["multiplier"])

        price_t = step_params["price"] * ((1.0 + step_params["monthly_price_growth"]) ** (t - 1))
        price_ratio = max(0.01, price_t / ref_price)
        demand_mult = price_ratio ** step_params["price_elasticity"]

        # Effective churn with price-increase shock
        churn_t = max(
            0.0,
            min(
                0.95,
                step_params["churn_rate_monthly"]
                + max(0.0, price_ratio - 1.0) * step_params["churn_price_sensitivity"],
            ),
        )

        # Customer acquisitions (paid + organic)
        paid_new = (step_params["marketing_spend_monthly"] / step_params["cac_base"]) * step_params["conversion_multiplier"] * (demand_mult ** 0.5)
        organic_new = step_params["organic_leads_monthly"] * demand_mult
        new_cust = max(0.0, paid_new + organic_new)

        # Stock-flow conservation identity
        churned_cust = customers * churn_t
        ending_cust = max(0.0, customers - churned_cust + new_cust)
        capacity_constrained = False
        if capacity_limit is not None and ending_cust > float(capacity_limit):
            ending_cust = float(capacity_limit)
            capacity_constrained = True

        # Optional seasonality array
        seasonality = constraints.get("seasonality")
        season_factor = 1.0
        if isinstance(seasonality, list) and len(seasonality) >= 12:
            season_factor = float(seasonality[(t - 1) % 12])

        units = ending_cust * step_params["units_per_customer"] * season_factor
        revenue = units * price_t
        var_cost = units * step_params["variable_cost_per_unit"]
        gross_profit = revenue - var_cost
        op_cost = step_params["fixed_cost_monthly"] + step_params["marketing_spend_monthly"]
        net_profit = gross_profit - op_cost
        cash = cash + net_profit

        gross_margin_pct = (gross_profit / revenue * 100.0) if revenue > 0 else 0.0

        total_revenue += revenue
        total_variable_cost += var_cost
        total_gross_profit += gross_profit
        total_operating_cost += op_cost
        total_net_profit += net_profit
        total_new_customers += new_cust
        total_churned += churned_cust

        monthly_series.append(
            {
                "month": t,
                "label": f"M{t}",
                "price": round(price_t, 2),
                "demand_multiplier": round(demand_mult, 4),
                "customers_start": round(customers, 2),
                "new_customers": round(new_cust, 2),
                "churned_customers": round(churned_cust, 2),
                "customers": round(ending_cust, 2),
                "churn_rate_pct": round(churn_t * 100.0, 2),
                "units": round(units, 2),
                "revenue": round(revenue, 2),
                "variable_cost": round(var_cost, 2),
                "gross_profit": round(gross_profit, 2),
                "operating_cost": round(op_cost, 2),
                "net_profit": round(net_profit, 2),
                "cumulative_profit": round(total_net_profit, 2),
                "cash": round(cash, 2),
                "gross_margin_pct": round(gross_margin_pct, 2),
                "capacity_constrained": capacity_constrained,
            }
        )
        customers = ending_cust

    avg_monthly_profit = total_net_profit / horizon_months
    runway_months = 999.0 if avg_monthly_profit >= 0 else max(0.0, cash / abs(avg_monthly_profit))
    gross_margin_pct_total = (total_gross_profit / total_revenue * 100.0) if total_revenue > 0 else 0.0
    net_margin_pct_total = (total_net_profit / total_revenue * 100.0) if total_revenue > 0 else 0.0

    summary = {
        "total_revenue": round(total_revenue, 2),
        "total_variable_cost": round(total_variable_cost, 2),
        "total_gross_profit": round(total_gross_profit, 2),
        "total_operating_cost": round(total_operating_cost, 2),
        "total_net_profit": round(total_net_profit, 2),
        "gross_margin_pct": round(gross_margin_pct_total, 2),
        "net_margin_pct": round(net_margin_pct_total, 2),
        "ending_customers": round(customers, 2),
        "ending_cash": round(cash, 2),
        "avg_monthly_profit": round(avg_monthly_profit, 2),
        "total_new_customers": round(total_new_customers, 2),
        "total_churned_customers": round(total_churned, 2),
        "runway_months": round(runway_months, 1),
    }

    return {
        "engine_version": ENGINE_VERSION,
        "run_type": "deterministic",
        "horizon_months": horizon_months,
        "params": params,
        "summary": summary,
        "monthly_series": monthly_series,
    }


def _sample_distributions(
    base_params: Dict[str, float],
    distributions: Dict[str, Dict[str, Any]],
    iterations: int,
    seed: int,
    correlations: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, np.ndarray]:
    """Generate reproducible parameter sample arrays using PCG64 with optional Gaussian copula correlation."""
    rng = np.random.Generator(np.random.PCG64(seed))
    dist_keys = [k for k in distributions.keys() if k in base_params]
    samples: Dict[str, np.ndarray] = {}

    # Optional correlated standard normals via Cholesky
    corr_normals: Dict[str, np.ndarray] = {}
    if correlations and len(dist_keys) >= 2:
        n_k = len(dist_keys)
        idx = {k: i for i, k in enumerate(dist_keys)}
        mat = np.eye(n_k, dtype=float)
        for c in correlations:
            a, b, rho = c.get("param_a"), c.get("param_b"), float(c.get("rho", 0.0))
            if a in idx and b in idx and a != b:
                rho = max(-0.95, min(0.95, rho))
                mat[idx[a], idx[b]] = rho
                mat[idx[b], idx[a]] = rho
        try:
            L = np.linalg.cholesky(mat)
            z = rng.standard_normal((iterations, n_k)) @ L.T
            for k, i in idx.items():
                corr_normals[k] = z[:, i]
        except np.linalg.LinAlgError:
            corr_normals = {}

    from scipy.stats import norm

    for k in dist_keys:
        spec = distributions[k]
        kind = spec.get("type", "normal")
        if k in corr_normals:
            u = np.clip(norm.cdf(corr_normals[k]), 1e-6, 1 - 1e-6)
        else:
            u = None

        if kind == "triangular":
            lo = float(spec.get("low", base_params[k] * 0.8))
            mode = float(spec.get("mode", base_params[k]))
            hi = float(spec.get("high", base_params[k] * 1.2))
            if lo > hi:
                lo, hi = hi, lo
            mode = max(lo, min(hi, mode))
            if lo == hi:
                arr = np.full(iterations, lo)
            elif u is not None:
                fc = (mode - lo) / (hi - lo)
                arr = np.where(
                    u < fc,
                    lo + np.sqrt(u * (hi - lo) * (mode - lo)),
                    hi - np.sqrt((1.0 - u) * (hi - lo) * (hi - mode)),
                )
            else:
                arr = rng.triangular(lo, mode, hi, size=iterations)
        elif kind == "uniform":
            lo = float(spec.get("low", base_params[k] * 0.85))
            hi = float(spec.get("high", base_params[k] * 1.15))
            if lo > hi:
                lo, hi = hi, lo
            arr = lo + u * (hi - lo) if u is not None else rng.uniform(lo, hi, size=iterations)
        elif kind == "lognormal":
            mean_val = max(1e-6, float(spec.get("mean", abs(base_params[k]) or 1.0)))
            sigma = max(1e-4, float(spec.get("sigma", 0.15)))
            mu = math.log(mean_val) - 0.5 * sigma**2
            if u is not None:
                arr = np.exp(mu + sigma * norm.ppf(u))
            else:
                arr = rng.lognormal(mean=mu, sigma=sigma, size=iterations)
        else:  # normal
            mean_val = float(spec.get("mean", base_params[k]))
            std_val = max(0.0, float(spec.get("std", abs(mean_val) * 0.12 if mean_val != 0 else 0.05)))
            if u is not None:
                arr = mean_val + std_val * norm.ppf(u)
            else:
                arr = rng.normal(loc=mean_val, scale=std_val, size=iterations)

        if "min" in spec and spec["min"] is not None:
            arr = np.maximum(arr, float(spec["min"]))
        if "max" in spec and spec["max"] is not None:
            arr = np.minimum(arr, float(spec["max"]))

        # Enforce hard domain bounds for stability
        if k in ("price", "reference_price", "cac_base"):
            arr = np.maximum(arr, 0.01)
        elif k == "churn_rate_monthly":
            arr = np.clip(arr, 0.0, 0.90)
        elif k == "price_elasticity":
            arr = np.clip(arr, -5.0, 0.0)
        elif k in ("starting_customers", "variable_cost_per_unit", "fixed_cost_monthly", "marketing_spend_monthly", "organic_leads_monthly"):
            arr = np.maximum(arr, 0.0)

        samples[k] = arr

    return samples


def _build_histogram(arr: np.ndarray, bins: int = 20) -> List[Dict[str, Any]]:
    counts, edges = np.histogram(arr, bins=bins)
    total = float(len(arr)) or 1.0
    return [
        {
            "bin_start": round(float(edges[i]), 2),
            "bin_end": round(float(edges[i + 1]), 2),
            "midpoint": round(float((edges[i] + edges[i + 1]) / 2.0), 2),
            "count": int(counts[i]),
            "probability": round(float(counts[i]) / total, 4),
        }
        for i in range(len(counts))
    ]


def _percentile_summary(arr: np.ndarray, breach_below: Optional[float] = None) -> Dict[str, Any]:
    out = {
        "mean": round(float(np.mean(arr)), 2),
        "std": round(float(np.std(arr)), 2),
        "p10": round(float(np.percentile(arr, 10)), 2),
        "p25": round(float(np.percentile(arr, 25)), 2),
        "p50": round(float(np.percentile(arr, 50)), 2),
        "p75": round(float(np.percentile(arr, 75)), 2),
        "p90": round(float(np.percentile(arr, 90)), 2),
        "min": round(float(np.min(arr)), 2),
        "max": round(float(np.max(arr)), 2),
    }
    if breach_below is not None:
        out["breach_threshold"] = breach_below
        out["breach_probability"] = round(float(np.mean(arr < breach_below)), 4)
    return out


def run_monte_carlo(
    raw_params: Dict[str, Any],
    distributions: Optional[Dict[str, Dict[str, Any]]] = None,
    horizon_months: int = 12,
    iterations: int = 1000,
    seed: int = 42,
    correlations: Optional[List[Dict[str, Any]]] = None,
    constraints: Optional[Dict[str, Any]] = None,
    thresholds: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Vectorized, seeded Monte Carlo simulation with percentiles, monthly bands, histograms, and breach probabilities."""
    params = _merge_params(raw_params)
    issues = validate_sim_params(params, horizon_months)
    if issues:
        raise ValueError("Invalid simulation parameters: " + "; ".join(issues))

    iterations = max(50, min(25000, int(iterations)))
    constraints = constraints or {}
    thresholds = thresholds or {}
    capacity_limit = constraints.get("capacity_limit")

    # Default uncertainty assumptions if user didn't specify any
    effective_dist = distributions if distributions else {
        "price_elasticity": {"type": "normal", "mean": params["price_elasticity"], "std": 0.25, "min": -3.5, "max": -0.1},
        "churn_rate_monthly": {"type": "normal", "mean": params["churn_rate_monthly"], "std": 0.012, "min": 0.005, "max": 0.35},
        "cac_base": {"type": "normal", "mean": params["cac_base"], "std": max(5.0, params["cac_base"] * 0.12), "min": 10.0},
        "conversion_multiplier": {"type": "triangular", "low": params["conversion_multiplier"] * 0.8, "mode": params["conversion_multiplier"], "high": params["conversion_multiplier"] * 1.2},
    }

    sampled = _sample_distributions(params, effective_dist, iterations, seed, correlations=correlations)

    def _vec(key: str) -> np.ndarray:
        return sampled[key] if key in sampled else np.full(iterations, params[key], dtype=float)

    customers = _vec("starting_customers").copy()
    cash = _vec("starting_cash").copy()
    ref_price = _vec("reference_price")
    base_price = _vec("price")
    elasticity = _vec("price_elasticity")
    var_cost_unit = _vec("variable_cost_per_unit")
    fixed_cost = _vec("fixed_cost_monthly")
    mktg_spend = _vec("marketing_spend_monthly")
    cac = _vec("cac_base")
    organic = _vec("organic_leads_monthly")
    conv_mult = _vec("conversion_multiplier")
    churn_base = _vec("churn_rate_monthly")
    churn_sens = _vec("churn_price_sensitivity")
    units_per_cust = _vec("units_per_customer")
    price_growth = _vec("monthly_price_growth")

    total_rev = np.zeros(iterations, dtype=float)
    total_gross = np.zeros(iterations, dtype=float)
    total_profit = np.zeros(iterations, dtype=float)

    monthly_bands: List[Dict[str, Any]] = []
    seasonality = constraints.get("seasonality")

    for t in range(1, horizon_months + 1):
        price_t = base_price * ((1.0 + price_growth) ** (t - 1))
        ratio = np.maximum(0.01, price_t / ref_price)
        demand_mult = ratio ** elasticity
        churn_t = np.clip(churn_base + np.maximum(0.0, ratio - 1.0) * churn_sens, 0.0, 0.95)
        new_c = np.maximum(0.0, (mktg_spend / cac) * conv_mult * np.sqrt(np.maximum(0.0, demand_mult)) + organic * demand_mult)
        customers = np.maximum(0.0, customers * (1.0 - churn_t) + new_c)
        if capacity_limit is not None:
            customers = np.minimum(customers, float(capacity_limit))

        season_factor = float(seasonality[(t - 1) % 12]) if isinstance(seasonality, list) and len(seasonality) >= 12 else 1.0
        units = customers * units_per_cust * season_factor
        rev = units * price_t
        gp = rev - (units * var_cost_unit)
        np_profit = gp - (fixed_cost + mktg_spend)
        cash = cash + np_profit

        total_rev += rev
        total_gross += gp
        total_profit += np_profit

        monthly_bands.append(
            {
                "month": t,
                "label": f"M{t}",
                "revenue_p10": round(float(np.percentile(rev, 10)), 2),
                "revenue_p50": round(float(np.percentile(rev, 50)), 2),
                "revenue_p90": round(float(np.percentile(rev, 90)), 2),
                "profit_p10": round(float(np.percentile(np_profit, 10)), 2),
                "profit_p50": round(float(np.percentile(np_profit, 50)), 2),
                "profit_p90": round(float(np.percentile(np_profit, 90)), 2),
                "cash_p10": round(float(np.percentile(cash, 10)), 2),
                "cash_p50": round(float(np.percentile(cash, 50)), 2),
                "cash_p90": round(float(np.percentile(cash, 90)), 2),
                "customers_p10": round(float(np.percentile(customers, 10)), 2),
                "customers_p50": round(float(np.percentile(customers, 50)), 2),
                "customers_p90": round(float(np.percentile(customers, 90)), 2),
            }
        )

    # Calculate top risk drivers via Spearman/Pearson correlation with total_net_profit
    risk_drivers: List[Dict[str, Any]] = []
    profit_std = float(np.std(total_profit))
    if profit_std > 1e-9:
        for k, arr in sampled.items():
            if np.std(arr) > 1e-9:
                corr = float(np.corrcoef(arr, total_profit)[0, 1])
                if not math.isnan(corr):
                    risk_drivers.append(
                        {
                            "parameter": k,
                            "correlation_with_profit": round(corr, 4),
                            "abs_impact": round(abs(corr), 4),
                            "direction": "positive" if corr >= 0 else "negative",
                        }
                    )
        risk_drivers.sort(key=lambda x: x["abs_impact"], reverse=True)

    det_ref = run_deterministic(params, horizon_months=horizon_months, constraints=constraints)

    return {
        "engine_version": ENGINE_VERSION,
        "run_type": "monte_carlo",
        "horizon_months": horizon_months,
        "iterations": iterations,
        "random_seed": seed,
        "distributions_used": effective_dist,
        "correlations_used": correlations or [],
        "deterministic_baseline": det_ref["summary"],
        "monthly_series": det_ref["monthly_series"],
        "monthly_bands": monthly_bands,
        "metrics": {
            "total_revenue": _percentile_summary(total_rev, breach_below=thresholds.get("total_revenue")),
            "total_net_profit": _percentile_summary(total_profit, breach_below=thresholds.get("total_net_profit", 0.0)),
            "ending_customers": _percentile_summary(customers, breach_below=thresholds.get("ending_customers")),
            "ending_cash": _percentile_summary(cash, breach_below=thresholds.get("ending_cash", 0.0)),
        },
        "histograms": {
            "total_net_profit": _build_histogram(total_profit, bins=20),
            "total_revenue": _build_histogram(total_rev, bins=20),
            "ending_cash": _build_histogram(cash, bins=20),
        },
        "risk_drivers": risk_drivers[:5],
        "disclaimer": (
            "Probabilistic outputs are conditional on the selected distributions, model equations, "
            "and input assumptions. They represent simulated estimates, not guaranteed future outcomes."
        ),
    }


def run_sensitivity_tornado(
    raw_params: Dict[str, Any],
    horizon_months: int = 12,
    target_metric: str = "total_net_profit",
    swing_pct: float = 0.20,
    constraints: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """One-way sensitivity analysis producing tornado chart bars ranked by total swing."""
    params = _merge_params(raw_params)
    base_res = run_deterministic(params, horizon_months=horizon_months, constraints=constraints)
    base_val = float(base_res["summary"].get(target_metric, 0.0))

    candidates = [
        ("price", "Unit Price"),
        ("price_elasticity", "Price Elasticity"),
        ("churn_rate_monthly", "Monthly Churn Rate"),
        ("marketing_spend_monthly", "Marketing Spend"),
        ("cac_base", "Base CAC"),
        ("variable_cost_per_unit", "Variable Cost / Unit"),
        ("fixed_cost_monthly", "Fixed Cost / Month"),
        ("units_per_customer", "Units / Customer"),
        ("conversion_multiplier", "Conversion Multiplier"),
        ("organic_leads_monthly", "Organic Leads"),
    ]

    bars: List[Dict[str, Any]] = []
    for key, label in candidates:
        cur = params[key]
        if key == "price_elasticity":
            lo = max(-4.5, cur * (1.0 + swing_pct))
            hi = min(-0.05, cur * (1.0 - swing_pct))
        elif key == "churn_rate_monthly":
            lo = max(0.0, cur * (1.0 - swing_pct))
            hi = min(0.85, cur * (1.0 + swing_pct))
        else:
            lo = max(0.01 if key in ("price", "cac_base") else 0.0, cur * (1.0 - swing_pct))
            hi = cur * (1.0 + swing_pct)

        p_lo = dict(params)
        p_lo[key] = lo
        p_hi = dict(params)
        p_hi[key] = hi

        val_lo = float(run_deterministic(p_lo, horizon_months, constraints)["summary"].get(target_metric, 0.0))
        val_hi = float(run_deterministic(p_hi, horizon_months, constraints)["summary"].get(target_metric, 0.0))
        swing = abs(val_hi - val_lo)

        bars.append(
            {
                "parameter": key,
                "label": label,
                "base_param": round(cur, 4),
                "low_param": round(lo, 4),
                "high_param": round(hi, 4),
                "low_outcome": round(val_lo, 2),
                "high_outcome": round(val_hi, 2),
                "delta_low": round(val_lo - base_val, 2),
                "delta_high": round(val_hi - base_val, 2),
                "swing": round(swing, 2),
            }
        )

    bars.sort(key=lambda b: b["swing"], reverse=True)
    return {
        "engine_version": ENGINE_VERSION,
        "run_type": "sensitivity",
        "target_metric": target_metric,
        "swing_pct": swing_pct,
        "baseline_value": round(base_val, 2),
        "tornado": bars,
        "monthly_series": base_res["monthly_series"],
        "summary": base_res["summary"],
    }


def run_parameter_sweep(
    raw_params: Dict[str, Any],
    sweep_param: str = "price",
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
    steps: int = 11,
    horizon_months: int = 12,
    constraints: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """1D parameter sweep returning KPI curves across a grid of parameter values."""
    params = _merge_params(raw_params)
    if sweep_param not in params:
        raise ValueError(f"Unknown sweep parameter: {sweep_param}")

    cur = params[sweep_param]
    lo = float(min_value) if min_value is not None else max(0.01 if sweep_param in ("price", "cac_base") else 0.0, cur * 0.75)
    hi = float(max_value) if max_value is not None else cur * 1.35
    steps = max(3, min(41, int(steps)))
    grid = np.linspace(lo, hi, steps)

    points: List[Dict[str, Any]] = []
    best_profit_point = None
    for val in grid:
        p = dict(params)
        p[sweep_param] = float(val)
        res = run_deterministic(p, horizon_months=horizon_months, constraints=constraints)
        pt = {
            "param_value": round(float(val), 4),
            "total_revenue": res["summary"]["total_revenue"],
            "total_net_profit": res["summary"]["total_net_profit"],
            "ending_customers": res["summary"]["ending_customers"],
            "ending_cash": res["summary"]["ending_cash"],
            "gross_margin_pct": res["summary"]["gross_margin_pct"],
        }
        points.append(pt)
        if best_profit_point is None or pt["total_net_profit"] > best_profit_point["total_net_profit"]:
            best_profit_point = pt

    return {
        "engine_version": ENGINE_VERSION,
        "run_type": "sweep",
        "sweep_param": sweep_param,
        "horizon_months": horizon_months,
        "points": points,
        "optimal_profit_point": best_profit_point,
        "summary": run_deterministic(params, horizon_months=horizon_months, constraints=constraints)["summary"],
    }


def explain_scenario_delta(
    baseline_params: Dict[str, Any],
    scenario_params: Dict[str, Any],
    horizon_months: int = 12,
    constraints: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Explain exact numerical difference between baseline and scenario via one-at-a-time engine attribution."""
    b_p = _merge_params(baseline_params)
    s_p = _merge_params(scenario_params)

    base_res = run_deterministic(b_p, horizon_months, constraints)
    scen_res = run_deterministic(s_p, horizon_months, constraints)

    b_sum = base_res["summary"]
    s_sum = scen_res["summary"]
    total_profit_delta = s_sum["total_net_profit"] - b_sum["total_net_profit"]
    total_rev_delta = s_sum["total_revenue"] - b_sum["total_revenue"]
    total_cust_delta = s_sum["ending_customers"] - b_sum["ending_customers"]

    drivers: List[Dict[str, Any]] = []
    for k in sorted(b_p.keys()):
        if abs(s_p[k] - b_p[k]) > 1e-9:
            isolated = dict(b_p)
            isolated[k] = s_p[k]
            iso_sum = run_deterministic(isolated, horizon_months, constraints)["summary"]
            profit_effect = iso_sum["total_net_profit"] - b_sum["total_net_profit"]
            rev_effect = iso_sum["total_revenue"] - b_sum["total_revenue"]
            cust_effect = iso_sum["ending_customers"] - b_sum["ending_customers"]
            pct_change = ((s_p[k] - b_p[k]) / abs(b_p[k]) * 100.0) if abs(b_p[k]) > 1e-9 else None
            drivers.append(
                {
                    "parameter": k,
                    "baseline_value": round(b_p[k], 4),
                    "scenario_value": round(s_p[k], 4),
                    "pct_change": round(pct_change, 2) if pct_change is not None else None,
                    "isolated_revenue_impact": round(rev_effect, 2),
                    "isolated_profit_impact": round(profit_effect, 2),
                    "isolated_customer_impact": round(cust_effect, 2),
                }
            )

    drivers.sort(key=lambda d: abs(d["isolated_profit_impact"]), reverse=True)
    sum_isolated = sum(d["isolated_profit_impact"] for d in drivers)
    interaction_effect = total_profit_delta - sum_isolated

    narrative_lines: List[str] = []
    if not drivers:
        narrative_lines.append("No parameter differences exist between this scenario and the baseline.")
    else:
        direction = "increases" if total_profit_delta >= 0 else "decreases"
        narrative_lines.append(
            f"Cumulative net profit {direction} by {abs(total_profit_delta):,.2f} "
            f"({(total_profit_delta / abs(b_sum['total_net_profit']) * 100.0) if abs(b_sum['total_net_profit']) > 1e-9 else 0.0:+.1f}%) "
            f"relative to baseline."
        )
        for d in drivers[:3]:
            sign = "+" if d["isolated_profit_impact"] >= 0 else ""
            pct_txt = f" ({d['pct_change']:+.1f}%)" if d["pct_change"] is not None else ""
            narrative_lines.append(
                f"Changing {d['parameter']} from {d['baseline_value']} to {d['scenario_value']}{pct_txt} "
                f"independently shifts profit by {sign}{d['isolated_profit_impact']:,.2f}."
            )
        if abs(interaction_effect) > 100:
            narrative_lines.append(
                f"Combined interaction effects across simultaneous parameter changes contribute {interaction_effect:+,.2f} to net profit."
            )

    return {
        "baseline_summary": b_sum,
        "scenario_summary": s_sum,
        "deltas": {
            "total_revenue": round(total_rev_delta, 2),
            "total_net_profit": round(total_profit_delta, 2),
            "ending_customers": round(total_cust_delta, 2),
            "ending_cash": round(s_sum["ending_cash"] - b_sum["ending_cash"], 2),
            "interaction_effect_profit": round(interaction_effect, 2),
        },
        "drivers": drivers,
        "narrative": " ".join(narrative_lines),
        "method": "One-at-a-time isolated simulation engine attribution plus residual interaction term.",
    }


def compare_actuals_and_calibrate(
    monthly_series: List[Dict[str, Any]],
    actuals: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compare simulated forecast against historical actuals and flag model drift."""
    sim_by_month = {int(row["month"]): row for row in monthly_series}
    rows: List[Dict[str, Any]] = []
    rev_ape: List[float] = []
    profit_err: List[float] = []
    cust_ape: List[float] = []

    for act in sorted(actuals, key=lambda r: int(r["month_index"])):
        m = int(act["month_index"])
        sim = sim_by_month.get(m)
        if not sim:
            continue
        act_rev = float(act["actual_revenue"])
        sim_rev = float(sim["revenue"])
        act_prof = float(act["actual_net_profit"])
        sim_prof = float(sim["net_profit"])
        act_cust = float(act["actual_customers"])
        sim_cust = float(sim["customers"])

        rev_var_pct = ((act_rev - sim_rev) / abs(sim_rev) * 100.0) if abs(sim_rev) > 1e-9 else 0.0
        rev_ape.append(abs(rev_var_pct))
        profit_err.append(act_prof - sim_prof)
        if abs(sim_cust) > 1e-9:
            cust_ape.append(abs((act_cust - sim_cust) / abs(sim_cust) * 100.0))

        rows.append(
            {
                "month": m,
                "label": act.get("period_label") or f"M{m}",
                "simulated_revenue": round(sim_rev, 2),
                "actual_revenue": round(act_rev, 2),
                "revenue_variance_pct": round(rev_var_pct, 2),
                "simulated_profit": round(sim_prof, 2),
                "actual_profit": round(act_prof, 2),
                "profit_variance": round(act_prof - sim_prof, 2),
                "simulated_customers": round(sim_cust, 2),
                "actual_customers": round(act_cust, 2),
            }
        )

    if not rows:
        return {"compared_months": 0, "drift_status": "insufficient_data", "rows": [], "recommendations": []}

    mape_rev = sum(rev_ape) / len(rev_ape)
    bias_profit = sum(profit_err) / len(profit_err)
    rmse_profit = math.sqrt(sum(e * e for e in profit_err) / len(profit_err))
    mape_cust = sum(cust_ape) / len(cust_ape) if cust_ape else 0.0

    if mape_rev <= 7.0:
        drift_status = "on_track"
    elif mape_rev <= 15.0:
        drift_status = "watch"
    else:
        drift_status = "drift_detected"

    recs: List[str] = []
    if mape_cust > 8.0:
        recs.append("Customer count diverges >8% from forecast; review churn_rate_monthly and conversion_multiplier.")
    if bias_profit < -2000:
        recs.append("Actual net profit trails forecast on average; inspect variable_cost_per_unit and fixed_cost_monthly assumptions.")
    elif bias_profit > 2000:
        recs.append("Actual net profit exceeds forecast on average; consider lowering churn_price_sensitivity or raising demand elasticity confidence.")
    if drift_status == "drift_detected":
        recs.append("Create a new model version with recalibrated parameters while preserving the historical version for auditability.")
    if not recs:
        recs.append("Model tracking is well-calibrated against reported actuals. Continue monthly monitoring.")

    return {
        "compared_months": len(rows),
        "revenue_mape_pct": round(mape_rev, 2),
        "customer_mape_pct": round(mape_cust, 2),
        "profit_bias": round(bias_profit, 2),
        "profit_rmse": round(rmse_profit, 2),
        "drift_status": drift_status,
        "rows": rows,
        "recommendations": recs,
    }
