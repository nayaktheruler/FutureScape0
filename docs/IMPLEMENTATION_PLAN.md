# Futurescape — Implementation Plan & Simulation Equations

## 1. Phase-by-Phase Execution Plan

| Phase | Scope | Acceptance Criteria |
|---|---|---|
| **0. Audit & Docs** | Repo audit, PRD, Architecture, Data Model, Threat Model, Decisions, Equations | All `/docs/*.md` created and aligned with greenfield workspace. |
| **1. Foundation** | Monorepo (`apps/web`, `apps/api`, `apps/worker`, `packages/contracts`, `infra`), Docker Compose, CI workflow, `.env.example` | Clean boot, health checks green, lint/typecheck config present. |
| **2. Identity & Multi-Tenancy** | Auth (email/password + Firebase Admin verification hook + TOTP MFA + email verification/reset tokens + revocation), orgs, invitations, 6 RBAC roles, audit events | Cross-tenant isolation tests pass; client `org_id`/`role` ignored. |
| **3. Data Ingestion & Profiling** | Secure CSV/XLSX upload, validation (ext/MIME/magic/zip-bomb), private storage, profiling (missing/outliers/dupes/dates/units), immutable dataset versions, confirmation step, formula-safe CSV export | Malformed/oversized/injection tests pass. |
| **4. Model Schema & Safe Parser** | Typed versioned models, variables, edges, cycle/unit/range/div-zero validation, safe AST expression parser, immutable published versions | Sandbox rejects unsafe AST nodes; valid formulas compute accurately. |
| **5. Real Simulation Engine** | SME Pricing & Growth deterministic model, Monte Carlo (seeded PCG64), one-way sensitivity tornado, parameter sweep, scenario delta explanation, forecast-vs-actual calibration | Known-answer tests, accounting identities, fixed-seed reproducibility, convergence tests pass. |
| **6. Async Worker Infrastructure** | Queue orchestrator (Redis + dev DB fallback), isolated worker with idempotency, cancellation, timeouts, progress logs | Retries never duplicate/overwrite completed runs. |
| **7. Enterprise UI** | Landing page, auth, onboarding, App Shell, Overview, Projects + Wizard, Scenario Control Room (React Flow + inspector + run console), Future Comparison (charts, P10/P50/P90 bands, tornado, "Why did this change?"), Data Sources, Models, Scenarios, Reports, Integrations, Team, Audit, Billing, Settings | Production Next.js build succeeds; zero fake production data; demo tenant clearly labeled. |
| **8. AI Copilot, Reports & Governance** | Provider-agnostic copilot with allowlisted typed tools + prompt-injection defense + local offline engine; PDF/CSV reports + revocable share links; comments, immutable approvals, retention/deletion, billing/quotas | Copilot never fabricates numbers; unauthorized roles blocked. |
| **9. Security Hardening & Final Audit** | Security review doc, deployment/backup/incident runbooks, full test suite execution, traceability check | All tests green; honest gap list documented. |

## 2. SME Pricing & Growth Model — Explicit Equations

For each monthly period $t = 1, \dots, H$ (horizon in months):

1. **Effective Price** (after optional monthly price growth or event override):
   $$P_t = P_{\text{base}} \cdot (1 + g_{\text{price}})^{t-1}$$
2. **Relative Price Ratio** vs reference price $P_{\text{ref}}$:
   $$r_t = \max\left(0.01, \frac{P_t}{P_{\text{ref}}}\right)$$
3. **Price Elasticity Demand Multiplier** (constant-elasticity model with elasticity $\varepsilon \le 0$):
   $$E_t = r_t^{\varepsilon}$$
   - When $P_t = P_{\text{ref}}$, $E_t = 1.0$.
   - When price rises 15% and $\varepsilon = -1.2$, $E_t = 1.15^{-1.2} \approx 0.8458$.
4. **Effective Customer Acquisition Cost (CAC)**:
   $$\text{CAC}_t = \text{CAC}_{\text{base}} \cdot (1 + 0.15 \cdot \max(0, \text{marketing\_saturation}_t))$$
   In the core model: new leads acquired from marketing spend $M_t$:
   $$\text{NewCustomers}_t = \max\left(0, \left(\frac{M_t}{\text{CAC}_{\text{base}}}\right) \cdot \text{conv\_mult} \cdot E_t^{\text{acq\_sens}} + \text{organic\_leads}_t \cdot E_t\right)$$
   (where $\text{acq\_sens} = 0.5$ moderates elasticity on paid demand so marketing spend and price interact realistically).
5. **Effective Monthly Churn Rate** (with price-increase churn shock):
   $$c_t = \text{clip}\left(c_{\text{base}} + \max(0, r_t - 1) \cdot \text{churn\_price\_sens}, 0, 0.95\right)$$
6. **Churned Customers & Ending Active Customers** (conservation identity):
   $$\text{Churned}_t = C_{t-1} \cdot c_t$$
   $$C_t = \max\left(0, C_{t-1} - \text{Churned}_t + \text{NewCustomers}_t\right)$$
   (With optional `capacity_limit` constraint capping active/served customers.)
7. **Units / Volume**:
   $$U_t = C_t \cdot u_{\text{per\_cust}} \cdot \text{seasonality}_t$$
8. **Revenue**:
   $$R_t = U_t \cdot P_t$$
9. **Costs & Profit** (exact accounting identities):
   $$\text{VariableCost}_t = U_t \cdot v_{\text{cost}}$$
   $$\text{GrossProfit}_t = R_t - \text{VariableCost}_t$$
   $$\text{OperatingCost}_t = F_{\text{fixed}} + M_t$$
   $$\text{NetProfit}_t = \text{GrossProfit}_t - \text{OperatingCost}_t$$
   $$\text{GrossMargin}_t = \begin{cases} \text{GrossProfit}_t / R_t & R_t > 0 \\ 0 & R_t = 0 \end{cases}$$
10. **Cash Balance & Runway**:
    $$\text{Cash}_t = \text{Cash}_{t-1} + \text{NetProfit}_t$$
    $$\text{RunwayMonths} = \begin{cases} \infty (\text{Cash Positive}) & \text{avg\_burn} \le 0 \\ \text{Cash}_H / \text{avg\_burn} & \text{avg\_burn} > 0 \end{cases}$$

### Uncertainty (Monte Carlo)
Each uncertain parameter $x$ draws $N$ reproducible samples using `numpy.random.Generator(PCG64(seed))` supporting:
- `normal` (mean, std, clamped to `[min, max]`)
- `triangular` (low, mode, high)
- `uniform` (low, high)
- `lognormal` (mean, sigma)
- Optional Gaussian copula correlation between pairs of inputs via Cholesky decomposition.

Outputs report: mean, std, P10, P25, P50 (median), P75, P90, min, max, and threshold breach probabilities (`P(profit < 0)`, `P(cash < threshold)`, or user-defined thresholds).
