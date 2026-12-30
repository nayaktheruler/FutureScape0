# Futurescape — Product Requirements Document (PRD)

**Product tagline:** Simulate the consequences. Decide with confidence.  
**Product promise:** Test the consequences before committing resources.  
**Core principle:** AI explains and helps define models; a real, deterministic and stochastic simulation engine calculates every number. AI never fabricates simulation outputs.

## 1. Market Positioning & Beachhead

Futurescape does **not** claim to be the world's first reality simulator. Established platforms include:
- **AnyLogic** — specialist simulation modeling, digital twins, GIS, and cloud execution.
- **Anaplan** — enterprise financial planning and scenario analysis.
- **Mesa** — open-source Python framework for agent-based modeling.

**Futurescape's position:** An AI-assisted, explainable decision-simulation operating system for ordinary business teams without specialist simulation engineers.

**Beachhead vertical (v1):** SME and mid-market business scenario planning — specifically **pricing, revenue, variable/fixed costs, marketing spend, customer acquisition, churn, growth, and cash runway**.

**Target users:**
- Founders and business owners
- Finance and strategy managers
- Operations managers
- Business consultants and fractional CFOs

**Deferred verticals (future model packs):** Retail inventory/demand, SaaS cohorts, manufacturing capacity/supply chain, discrete-event queues, agent-based emergent dynamics, GIS/traffic/agriculture.

## 2. Core Differentiators

1. Natural-language decision description → structured draft model specification.
2. Mandatory, editable assumption review before simulation execution (source, unit, range, owner, confidence).
3. Explicit simulation engine combining deterministic equations, Monte Carlo uncertainty, sensitivity tornado analysis, and parameter sweeps.
4. Full traceability: every output links to run ID, model version, scenario snapshot, dataset version, random seed, and engine version.
5. Explainable **"Why did this change?"** delta decomposition grounded in actual parameter differences and computed outputs.
6. Continuous learning loop: **Forecast vs Actual** tracking and parameter calibration recommendations.
7. Enterprise-minded multi-tenant RBAC, immutable audit logs, approvals, and governance.
8. Non-AI core workflow: every simulation feature works completely without external LLM credentials.

## 3. End-to-End User Workflow

1. Create account, verify email, create or join organization.
2. Configure workspace (size, industry, currency, timezone, planning horizon).
3. Create a decision project (statement, owner, deadline, horizon, currency, success metrics, risk tolerance, confidentiality).
4. Select a model template (`sme_pricing_growth`, or custom blank model) or draft with AI Copilot.
5. Upload CSV/XLSX business data; backend validates size, extension, MIME, and signature.
6. Review data quality profile (missing values, outliers, duplicates, invalid dates, inconsistent units, suspicious columns) and explicitly confirm dataset version.
7. Inspect and edit every model variable, unit, range, formula, provenance, and assumption confidence.
8. Design scenarios: Baseline, Optimistic, Downside, Stress Test, and Custom variants.
9. Run deterministic projection, Monte Carlo uncertainty analysis (seeded), one-way sensitivity tornado, or parameter sweep via asynchronous worker.
10. Explore outcomes in **Future Comparison**: KPI deltas, monthly time-series with P10/P50/P90 bands, outcome distributions, breach probabilities, tornado chart, top 5 risk drivers, data warnings, and model limitations.
11. Ask the AI Decision Copilot grounded exclusively in persisted run data and approved metadata.
12. Collaborate via comments/mentions and formal immutable approval workflow.
13. Export PDF and CSV (formula-injection protected) decision briefs and revocable share links.
14. Import actual monthly performance and compare **Actual vs Simulated** with drift alerts and calibration recommendations.

## 4. Roles & Permissions (RBAC)

| Role | Capabilities |
|---|---|
| **Owner** | Full org control, billing, org deletion, all admin privileges |
| **Admin** | Manage members, invitations, integrations, policies, and projects |
| **Model Builder** | Create/edit models, datasets, and scenarios; validate and publish model versions |
| **Analyst** | Run simulations, view authorized results, export reports, propose comments |
| **Viewer** | Read-only access to granted projects and approved reports |
| **Auditor** | Read-only access to immutable audit events and approved artifacts |

## 5. Non-Functional Requirements

- Strict multi-tenant isolation (`organization_id` on every tenant-owned entity; server-side authorization on every endpoint).
- Safe formula evaluation using a restricted AST expression parser (never `eval`, `exec`, or arbitrary Python).
- Reproducible stochastic simulations using explicit random seeds (`numpy.random.Generator` / PCG64).
- Idempotent simulation run creation (`Idempotency-Key` support) and immutable scenario snapshots.
- No fake live numbers in production screens. Demo data lives only in an explicitly labeled synthetic demo organization (`is_demo=true`).
- WCAG 2.2 AA target: keyboard accessibility, clear focus rings, semantic color usage, high contrast.
- AI security guided by **NIST AI RMF** / **NIST AI 600-1** and **OWASP GenAI Security Project**.

## 6. Pilot Definition of Done

A design partner can:
1. Create an organization and invite a colleague.
2. Create a decision project.
3. Upload an anonymized CSV/XLSX business dataset.
4. Review data quality warnings and confirm its use.
5. Create or select the SME Pricing & Growth model.
6. Inspect and approve assumptions.
7. Run Baseline and at least three alternative scenarios.
8. Run a Monte Carlo simulation with a reproducible seed.
9. Compare outcomes and identify top sensitivity/risk drivers.
10. Export a PDF/CSV decision brief with assumptions and limitations.
11. Restrict access by RBAC role.
12. Inspect an immutable audit trail of sensitive actions.
