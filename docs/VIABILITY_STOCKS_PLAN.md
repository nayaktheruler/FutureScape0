# Futurescape — Business Viability & Stock Market Intelligence Implementation Plan

## 1. Repository Audit Summary (Reusable Services)
Existing production foundation preserved intact:
- **Backend:** FastAPI modular monolith (`apps/api/app/main.py`) with CORS, structured JSON logging, `/health`, `/api/health`, rate limiting (`core/rate_limit.py`), `scrypt` + HS256 JWT + Firebase RS256 verification (`api/v1/auth.py`), 6-role RBAC (`core/rbac.py`), audit trail (`core/deps.py:record_audit`).
- **Database:** SQLAlchemy 2.0 + Alembic migrations (`0001_initial_schema`, `0002_startup_intelligence`) supporting SQLite WAL locally and PostgreSQL in production.
- **Storage & Security:** Private storage abstraction (`core/storage.py`) supporting local filesystem + real `boto3` AWS S3 (`AES256`, presigned GET URLs, org/project key hierarchy), magic-byte upload validator (`core/security.py:validate_upload_file`), CSV formula sanitization, prompt-injection detection, and PII redaction.
- **Data & Reporting:** CSV/XLSX profiler (`services/data_profiler.py`), safe AST parser (`engine/safe_parser.py`), ReportLab PDF generator (`services/reports.py`).
- **Frontend:** Next.js 15 + React 19 + TypeScript + Tailwind v4 + Recharts + TanStack Query, supporting both **Cosmic Dark** and **Aura Light** themes (`components/ThemeToggle.tsx`).

## 2. New Architecture Extensions
1. **Database Models (`models/intelligence_entities.py` + migration `0003_viability_and_stocks.py`):**
   `business_analyses`, `business_research_sources`, `ml_model_records`, `stock_instruments`, `market_data_snapshots`, `stock_price_bars`, `stock_watchlists`, `stock_alerts`.
2. **Module 1 Engines (`engine/viability.py`, `engine/ml_pipeline.py`):**
   - Document extraction (`.pdf` via `pypdf`, `.csv`/`.xlsx` via pandas/openpyxl) with size/type/signature validation & prompt-injection flags.
   - Explicit financial viability engine computing TAM/SAM/SOM, margins, break-even, burn, runway, CAC, LTV, LTV:CAC, payback, ROI, funding need, risk exposure, 4 honest assessments (`PROMISING`, `PROMISING WITH RISKS`, `HIGH RISK`, `INSUFFICIENT EVIDENCE`), and seeded Monte Carlo scenarios (Optimistic / Baseline / Pessimistic).
   - Genuine `scikit-learn` ML pipeline with dataset quality checks (class imbalance, leakage, missing values), baseline comparison, time-aware/stratified validation, feature importance, joblib artifact persistence, and honest `INSUFFICIENT_LABELLED_DATA` gate (never trains on fake synthetic data!).
   - Downloadable executive PDF viability report (ReportLab).
3. **Module 2 Engines (`services/market_providers.py`, `engine/technicals.py`):**
   - Provider adapter architecture supporting **Twelve Data** (`TWELVEDATA_API_KEY`), **Alpha Vantage** (`ALPHAVANTAGE_API_KEY`), and an authorized Indian exchange vendor hook (`TRUEDATA_API_KEY`) — explicitly **excluding** NSE MCP (non-commercial) and scraping.
   - TTL caching, timeout/retry, freshness labels (`real_time`, `delayed`, `end_of_day`, `unavailable`), and honest `provider_not_configured` states (never fabricates stock prices or gainers/losers!).
   - Pure NumPy/pandas technical indicator engine: SMA, EMA, RSI (14), MACD (12/26/9), Bollinger Bands (20, 2σ), volume ratio, annualized volatility, crossover signals, and pivot support/resistance.
   - Tenant-isolated Watchlists, Alerts, and grounded AI Stock Research Assistant.
4. **APIs (`api/v1/viability.py`, `api/v1/stocks.py`):** Mounted under `/v1/viability/*` and `/v1/stocks/*`.
5. **UI Pages (`apps/web/src/app/(app)/`):**
   - `/viability` — Business Viability workspace (guided form, PDF/CSV/XLSX upload, financial metrics, scenarios, PDF report, research sources with citations, ML Model Insights, Analysis History).
   - `/stocks` — Stock Market Intelligence (Market Overview, NSE/BSE Explorer, Company Research, Technical Analysis charts, AI Stock Assistant, Watchlists & Alerts).
   - Both fully integrated into `AppShell` navigation and supporting **Aura Light** + **Cosmic Dark**.
