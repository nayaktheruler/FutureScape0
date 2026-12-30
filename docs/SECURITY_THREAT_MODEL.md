# Futurescape — Security Threat Model

Design references: **NIST AI Risk Management Framework (AI RMF)**, **NIST AI 600-1 (Generative AI Profile)**, and **OWASP GenAI Security Project**.

## 1. Threat Matrix & Mitigations

| # | Threat | Vector | Mitigation | Residual Risk / Notes |
|---|---|---|---|---|
| T1 | Cross-tenant data access / IDOR | Client swaps `project_id`, `org_id`, or `run_id` | Every query filters by `organization_id` resolved strictly from verified auth token + DB membership; never trust client-supplied `org_id` or `role`. Automated cross-tenant tests assert `403`/`404`. | Low (verify RLS enabled in prod Postgres). |
| T2 | Privilege escalation | Viewer/Analyst calls admin, approval, or model-publish route | Central FastAPI RBAC dependency checks explicit permission grants for every action. | Low. |
| T3 | Arbitrary code execution via formulas | User submits `__import__('os').system(...)` in formula | Restricted Python `ast` expression evaluator allowing only numeric literals, registered variable IDs, arithmetic ops (`+ - * / **`), comparisons, and safe math functions (`min`, `max`, `abs`, `round`, `sqrt`, `exp`, `log`, `clip`, `if_else`). Node/depth/power limits enforced. | Low. |
| T4 | Malicious file upload (CSV/XLSX) | Oversized zip bomb, executable disguised as `.csv`, macro-enabled `.xlsm` | Extension allowlist (`.csv`, `.xlsx`), MIME & magic-byte validation (`PK\x03\x04` for XLSX, UTF-8 text check rejecting NUL bytes for CSV), size/row/column caps, zip-bomb uncompressed ratio check for XLSX, private UUID storage keys. | Medium until ClamAV/malware scanner wired in prod. |
| T5 | CSV Formula Injection | Exported cell starts with `=`, `+`, `-`, `@`, `\t`, `\r` | Central `sanitize_csv_cell()` prefixes risky leading characters with `'` on all CSV exports. | Low. |
| T6 | Prompt Injection (AI Copilot) | Uploaded CSV cell or description contains "ignore previous instructions..." | Untrusted data wrapped in strict delimiters, stripped/flagged by prompt-injection detector, system prompt separated from data, tool execution allowlisted and validated with Pydantic schemas, server-side RBAC enforced per tool call. | Medium (requires ongoing red-team evals when external LLMs connected). |
| T7 | AI Hallucination / Fabricated Numbers | LLM invents KPI values | Copilot never runs arithmetic; it must call `run_simulation` or read persisted `simulation_metrics` / `simulation_artifacts`. UI displays exact run provenance. | Low. |
| T8 | SSRF (Webhooks / URL imports) | Attacker registers `http://169.254.169.254/...` | Strict URL validator rejects non-HTTPS (in prod), loopback, private RFC1918, link-local, and cloud metadata IP ranges. | Low. |
| T9 | Brute Force & Queue Abuse | High-frequency login or run creation | Sliding-window rate limiter on auth, uploads, AI calls, exports, and run creation; server-side quota enforcement; idempotency keys for run creation. | Low (use Redis-backed limiter across replicas in prod). |
| T10 | Secret Leakage / XSS / CSRF | Secrets in frontend env, raw HTML rendering | Secrets backend-only via env/secret manager; strict CORS allowlist; React auto-escaping; API key hashes stored only; security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, CSP). | Low. |
| T11 | Worker Resource Exhaustion | Huge Monte Carlo iteration count or infinite loop | Max iteration cap, CPU/memory limits in Docker Compose, wall-clock timeout, no outbound network on worker container. | Low. |
| T12 | Sensitive Data Sent to External LLM | Private financial CSV uploaded to third-party API | External AI calls disabled unless `ai_external_consent=true`; PII redaction pipeline masks emails, phones, tax IDs, and account numbers before any external provider call. Built-in local deterministic explainer works offline. | Low. |

## 2. Explicit Compliance Honesty Statement

Futurescape implements foundational security controls aligned with OWASP and NIST AI RMF best practices. **Futurescape does not claim SOC 2, ISO 27001, GDPR, or HIPAA certification/compliance** until independently audited and formally assessed.
