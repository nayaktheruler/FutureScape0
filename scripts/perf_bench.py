"""Futurescape — Real Engine & Live API Performance Benchmark."""
from __future__ import annotations

import concurrent.futures
import json
import os
import statistics
import sys
import time
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.engine.simulator import run_deterministic, run_monte_carlo, run_parameter_sweep, run_sensitivity_tornado
from app.engine.startup_sim import run_survival_simulation, run_what_if_grid

API_BASE = "http://127.0.0.1:8000"


def bench_engine() -> dict:
    out = {}
    t0 = time.perf_counter()
    run_deterministic({"starting_cash": 100000.0, "price": 120.0}, horizon_months=12)
    out["deterministic_12m_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    for iters in (1000, 10000):
        t0 = time.perf_counter()
        run_monte_carlo({"price": 138.0, "reference_price": 120.0}, iterations=iters, seed=42)
        out[f"monte_carlo_{iters}_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    t0 = time.perf_counter()
    run_sensitivity_tornado({"price": 120.0}, swing_pct=0.20)
    out["sensitivity_tornado_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    t0 = time.perf_counter()
    run_parameter_sweep({"price": 120.0}, sweep_param="price", min_value=80, max_value=180, steps=21)
    out["parameter_sweep_21_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    t0 = time.perf_counter()
    run_survival_simulation(
        available_capital=500000,
        monthly_revenue=80000,
        operating_costs=60000,
        marketing_spend=20000,
        salaries_monthly=50000,
        other_obligations=10000,
        monthly_growth_rate=0.08,
        monthly_churn_rate=0.04,
        horizon_months=18,
        iterations=1000,
        seed=42,
    )
    out["survival_mc_1000_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    t0 = time.perf_counter()
    run_what_if_grid(
        available_capital=500000,
        monthly_revenue=80000,
        monthly_expenses=140000,
        marketing_spend=20000,
        monthly_growth_rate=0.08,
        monthly_churn_rate=0.04,
        horizon_months=12,
    )
    out["what_if_grid_125_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    return out


def bench_api_endpoint(client: httpx.Client, method: str, path: str, headers: dict | None = None, runs: int = 10) -> dict:
    lats = []
    errors = 0
    for _ in range(runs):
        t0 = time.perf_counter()
        r = client.request(method, f"{API_BASE}{path}", headers=headers)
        lats.append((time.perf_counter() - t0) * 1000)
        if r.status_code >= 400:
            errors += 1
    lats.sort()
    return {
        "runs": runs,
        "errors": errors,
        "avg_ms": round(statistics.mean(lats), 2),
        "p50_ms": round(lats[int(len(lats) * 0.50)], 2),
        "p95_ms": round(lats[min(len(lats) - 1, int(len(lats) * 0.95))], 2),
        "max_ms": round(max(lats), 2),
    }


def bench_concurrency(path: str, headers: dict | None = None, total: int = 40, workers: int = 10) -> dict:
    def _one(_i: int):
        t0 = time.perf_counter()
        with httpx.Client(timeout=10.0) as c:
            r = c.get(f"{API_BASE}{path}", headers=headers)
        return r.status_code, (time.perf_counter() - t0) * 1000

    t_start = time.perf_counter()
    codes = []
    lats = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for code, ms in ex.map(_one, range(total)):
            codes.append(code)
            lats.append(ms)
    wall_s = time.perf_counter() - t_start
    lats.sort()
    return {
        "total_requests": total,
        "concurrency": workers,
        "wall_seconds": round(wall_s, 3),
        "req_per_sec": round(total / max(0.001, wall_s), 1),
        "errors": sum(1 for c in codes if c >= 400),
        "p50_ms": round(lats[int(len(lats) * 0.50)], 2),
        "p95_ms": round(lats[min(len(lats) - 1, int(len(lats) * 0.95))], 2),
    }


def main() -> None:
    results = {"engine": bench_engine()}
    with httpx.Client(timeout=10.0) as c:
        demo = c.post(f"{API_BASE}/v1/auth/demo-session")
        demo.raise_for_status()
        tok = demo.json()["access_token"]
        hdrs = {"Authorization": f"Bearer {tok}"}

        results["api_endpoints"] = {
            "GET /api/health": bench_api_endpoint(c, "GET", "/api/health", runs=15),
            "GET /v1/overview": bench_api_endpoint(c, "GET", "/v1/overview", headers=hdrs, runs=15),
            "GET /v1/projects": bench_api_endpoint(c, "GET", "/v1/projects", headers=hdrs, runs=15),
            "GET /v1/startup/digital-twin": bench_api_endpoint(c, "GET", "/v1/startup/digital-twin", headers=hdrs, runs=10),
            "GET /v1/stocks/search?q=TCS": bench_api_endpoint(c, "GET", "/v1/stocks/search?q=TCS", headers=hdrs, runs=15),
            "GET /v1/health/metrics": bench_api_endpoint(c, "GET", "/v1/health/metrics", headers=hdrs, runs=10),
        }
        results["concurrency"] = {
            "GET /api/health (40 req, 10 workers)": bench_concurrency("/api/health", total=40, workers=10),
            "GET /v1/overview (30 req, 10 workers)": bench_concurrency("/v1/overview", headers=hdrs, total=30, workers=10),
        }
        # Measure metrics telemetry snapshot
        results["live_metrics_snapshot"] = c.get(f"{API_BASE}/v1/health/metrics", headers=hdrs).json()
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
