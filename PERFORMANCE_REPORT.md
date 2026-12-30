# Futurescape — Performance Report

**Benchmark Date:** 2026-12-26  
**Benchmark Script:** `scripts/perf_bench.py` (re-runnable anytime)  
**Environment:** Windows local dev stack (single Uvicorn reload worker, SQLite WAL, Next.js dev mode)

---

## 1. Simulation Engine Benchmarks (Measured)

| Workload | Measured Latency | Notes |
| --- | --- | --- |
| Deterministic 12-month simulation | **0.21 ms** | Pure Python loop |
| Monte Carlo 1,000 iterations (cold first call) | **1,363.23 ms** | Includes one-time NumPy/SciPy lazy import overhead |
| Monte Carlo 10,000 iterations (warm vectorized NumPy) | **35.90 ms** | ~278k iterations/sec |
| Sensitivity Tornado sweep | **1.87 ms** | Sorted by absolute swing |
| Parameter sweep (21 price steps) | **2.50 ms** | Includes optimal profit point |
| Startup Survival Monte Carlo (1,000 iter, 18 mo) | **4.85 ms** | Seeded reproducible distribution |
| What-If Grid (125 parameter combinations) | **4.39 ms** | Instant interactive response |

---

## 2. Live API Endpoint Latency (Measured, 0% Errors)

| Endpoint | Runs | Errors | Avg (ms) | P50 (ms) | P95 (ms) | Max (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /api/health` | 15 | 0 | 2.11 | 1.98 | 3.38 | 3.38 |
| `GET /v1/overview` | 15 | 0 | 17.81 | 7.04 | 162.13 | 162.13 |
| `GET /v1/projects` *(after N+1 fix)* | 15 | 0 | 6.99 | 6.73 | 13.61 | 13.61 |
| `GET /v1/startup/digital-twin` | 10 | 0 | 9.11 | 6.91 | 30.21 | 30.21 |
| `GET /v1/stocks/search?q=TCS` | 15 | 0 | 7.55 | 6.09 | 27.50 | 27.50 |
| `GET /v1/health/metrics` | 10 | 0 | 6.32 | 6.52 | 7.52 | 7.52 |

*First-request outlier (`162.13 ms` on `/v1/overview`) reflects cold SQLAlchemy connection/query plan compilation.*

---

## 3. Concurrency & Throughput (Single Dev Worker)

| Scenario | Total Req | Concurrency | Wall Time | Throughput | Errors | P50 (ms) | P95 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `GET /api/health` | 40 | 10 workers | 1.918 s | **20.9 req/s** | 0 | 464.95 | 489.57 |
| `GET /v1/overview` | 30 | 10 workers | 1.630 s | **18.4 req/s** | 0 | 529.79 | 558.03 |

*Note: Tested against a single `--reload` Uvicorn dev process with SQLite and Windows loopback TCP overhead. Production multi-worker deployment with PostgreSQL connection pooling (`pool_size=10, max_overflow=20`) and Redis caching will deliver substantially higher concurrent throughput.*

---

## 4. Process Memory Footprint (Live Dev Snapshot)

| Process | Working Set (MB) | Notes |
| --- | --- | --- |
| FastAPI Python (`uvicorn`) | **207.3 MB** | Includes NumPy, Pandas, SciPy, scikit-learn, ReportLab |
| Next.js Dev Compiler (`node`) | **1,371.0 MB** | Dev-mode webpack compiler cache; production `next start` is substantially smaller |

---

## 5. Frontend Production Bundle Size (`next build`)
- Shared First Load JS: **103 kB**
- Auth pages: `/login` **164 kB**, `/signup` **161 kB**
- Core dashboards: `/overview` **121 kB**, `/projects` **122 kB**, `/settings` **169 kB**, `/cofounder` **119 kB**
- Chart-heavy pages: `/comparison` **233 kB**, `/survival` **233 kB**, `/viability` **231 kB**, `/stocks` **229 kB**
- Interactive node graph: `/studio` **179 kB** (`57.9 kB` page JS)

---

## 6. Performance Improvements Implemented & Next Optimizations
- **Implemented:** Eliminated `4 × N` N+1 count queries in `GET /v1/projects` by replacing per-project queries with 4 batched `GROUP BY project_id` queries (now `6.73 ms` P50).
- **Implemented:** Added bounded stale-bucket pruning to `SlidingWindowRateLimiter` to prevent long-running memory growth.
- **Recommended for scale:**
  1. Pre-warm NumPy/SciPy simulation modules on worker startup to eliminate the cold-start `1.36s` first Monte Carlo call.
  2. Run `uvicorn` with `--workers 2–4` (no `--reload`) behind Nginx/Caddy + PostgreSQL 16 + Redis in production.
  3. Enable Redis queue (`RUN_SYNC_DEV_FALLBACK=false`) so heavy Monte Carlo (25k iter) and ML training jobs run in isolated `apps/worker` containers without blocking API threads.
  4. Consolidate `package-lock.json` lockfiles to eliminate Next.js workspace root inference warning.
  5. Consider code-splitting `recharts` / 3D Canvas components with `next/dynamic` (`ssr: false`) on heavy analytics pages to trim initial JS payload further.
