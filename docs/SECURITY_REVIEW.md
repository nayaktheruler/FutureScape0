# Futurescape — Security Review & Traceability Matrix

## 1. Automated Security Verification Summary

All 21 automated tests in `apps/api/tests/test_futurescape.py` pass, covering:

| Control | Test / Evidence | Status |
|---|---|---|
| Safe AST formula sandbox (blocks `__import__`, `eval`, `exec`, `open`, `lambda`, dunder attrs, huge exponents, unknown vars) | `test_safe_parser_blocks_attacks` | Verified |
| Cross-tenant isolation / IDOR (`X-Organization-Id` spoofing, foreign project/org/run/export reads & deletes) | `test_cross_tenant_isolation_and_rbac` | Verified |
| RBAC enforcement (Viewer blocked from project creation, approvals, and audit logs) | `test_cross_tenant_isolation_and_rbac` | Verified |
| Upload validation (extension, MIME/magic-byte signature, binary NUL, macro XLSX, zip-bomb ratio, size cap) | `test_upload_validation` + API test | Verified |
| CSV formula injection protection (`=`, `+`, `-`, `@`, `\t`, `\r` neutralized) | `test_csv_formula_injection_protection` | Verified |
| SSRF protection on webhooks (HTTPS required, loopback/RFC1918/metadata blocked) | `test_ssrf_url_validation` | Verified |
| AI Copilot prompt-injection defense & tool-grounded evidence | `test_cross_tenant_isolation_and_rbac` | Verified |
| Token revocation on logout & session versioning | `test_cross_tenant_isolation_and_rbac` | Verified |
| Idempotent simulation run creation (`Idempotency-Key`) | `test_cross_tenant_isolation_and_rbac` | Verified |
| Deterministic accounting identities & customer stock-flow conservation | `test_deterministic_accounting_identities` | Verified |
| Monte Carlo fixed-seed reproducibility (PCG64) & Gaussian copula correlations | `test_monte_carlo_seed_reproducibility`, `test_monte_carlo_correlated_inputs` | Verified |
| PDF & CSV decision brief export | `test_cross_tenant_isolation_and_rbac` | Verified |

## 2. Honest Production Readiness Gaps (Before Enterprise Launch)

Futurescape implements strong foundational controls aligned with **NIST AI RMF** and **OWASP GenAI Security Project**. It does **not** claim SOC 2, ISO 27001, GDPR, or HIPAA certification. Remaining items before enterprise production launch:

1. **Managed Infrastructure:** Deploy on managed PostgreSQL (with RLS enabled as defense-in-depth), managed Redis (for distributed rate limiting and multi-worker job queueing), and encrypted S3/GCS object storage with versioning.
2. **Identity Provider:** Configure Firebase Admin credentials (`FIREBASE_PROJECT_ID`, `FIREBASE_CREDENTIALS_PATH`) and enforce MFA for Admin/Owner roles; add SAML/OIDC SSO for Enterprise plans.
3. **Malware Scanning:** Integrate ClamAV or cloud malware scanning on uploaded CSV/XLSX files before parsing.
4. **External Secret Manager & TLS:** Store `JWT_SECRET_KEY`, DB credentials, and API keys in a dedicated secret manager; terminate TLS 1.2+ at ingress.
5. **External Security Assessment:** Run SAST/DAST, dependency/container vulnerability scans in CI, load testing on workers, and third-party penetration testing.
6. **Legal & Compliance:** Review Terms of Service, Privacy Notice, DPA, and customer retention commitments.
