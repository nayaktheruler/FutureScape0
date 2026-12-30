# Futurescape — Security Audit Report

**Audit Date:** 2026-12-26  
**Standards Referenced:** OWASP Top 10, OWASP GenAI Top 10, NIST AI RMF

---

## 1. Executive Summary
- **Hardcoded Secrets in Codebase:** **0** (`115` source/config/doc files scanned via `scripts/audit_system.py`).
- **Frontend XSS Patterns:** **0** `dangerouslySetInnerHTML`, **0** `eval()`, **0** `new Function()`. Only `el.innerHTML = ""` inside `firebase.ts` to clear the empty reCAPTCHA mount node.
- **SQL Injection:** **Protected** — all DB queries use SQLAlchemy 2.0 parameterized ORM statements.
- **Formula / Code Execution Sandbox:** **Protected** — `safe_parser.py` blocks `__import__`, `eval`, `exec`, `open`, `lambda`, dunder attributes, and huge exponents (`2**1000`). Verified by 8 unit tests.
- **Critical Unresolved Vulnerabilities:** **0** (all code-level high-risk issues discovered during audit were fixed immediately).
- **Remaining Open Risk (Medium/High):** Transitive `postcss <=8.5.17` build-time advisory in `apps/web` (requires major `next@16.5.3` upgrade), plus external config items below.

---

## 2. Vulnerabilities Discovered & Fixed in This Audit

| Severity | Area / File | Issue | Fix Applied | Status |
| --- | --- | --- | --- | --- |
| **HIGH** | `apps/api/app/api/v1/viability.py` (`/ml/train`) | Missing file size cap, magic-byte/macro/zip-bomb validation, and rate limiting on ML dataset upload | Applied `validate_upload_file()` and `rate_limiter.check` (`10 / 300s`) | **Fixed & Tested** |
| **MEDIUM** | `apps/api/app/api/v1/viability.py` (`/upload-doc`) | Skipped XLSX macro/zip-bomb & CSV NUL/executable validation and rate limiting | Applied `validate_upload_file()` for CSV/XLSX and `rate_limiter.check` (`20 / 300s`) | **Fixed & Tested** |
| **MEDIUM** | `apps/api/app/api/v1/startup.py`, `viability.py` | User-supplied `source_url` / `website` accepted non-HTTP schemes (`javascript:`, `data:`) | Added `validate_http_url()` enforcing `http://`/`https://` only | **Fixed & Tested** |
| **MEDIUM** | `apps/api/app/api/v1/data_models.py` | Raw `original_filename` interpolated into `Content-Disposition` header | Added `sanitize_download_filename()` stripping quotes, CR/LF, and path separators | **Fixed & Tested** |
| **MEDIUM** | `apps/api/app/api/v1/auth.py` (`/firebase`) | Missing rate limit, missing explicit `aud`/`iss` defense-in-depth check, silent `firebase_uid` overwrite on email match | Added `rate_limiter.check`, explicit `aud`/`iss` assertions, `409 ACCOUNT_LINK_CONFLICT`, `IntegrityError` handling, audit event | **Fixed & Tested** |
| **MEDIUM** | `apps/api/app/api/v1/governance.py` (`/api-keys`) | Arbitrary strings allowed in API key `scopes` | Validated all scopes strictly against `ALL_PERMISSIONS` (`400 INVALID_SCOPES`) | **Fixed & Tested** |
| **MEDIUM** | `apps/api/app/api/v1/simulations.py` | Result artifact read relied solely on DB row filter without storage key prefix verification | Added `storage.verify_key_belongs_to_org()` defense-in-depth | **Fixed** |
| **MEDIUM** | `apps/api/app/core/rate_limit.py` | Unbounded in-memory bucket dictionary could grow over time | Added periodic stale bucket pruning with `max_buckets=5000` | **Fixed & Tested** |
| **MEDIUM** | `apps/api/app/main.py` | Missing HSTS header in production and missing weak-secret/wildcard-CORS startup warnings | Added `Strict-Transport-Security` when `APP_ENV=production` and startup security warnings | **Fixed** |
| **LOW** | `apps/api/app/api/v1/stocks.py` | Missing rate limits on search, technicals, and assistant routes | Added `rate_limiter.check` to all three routes | **Fixed** |

---

## 3. Open Security Findings & Residual Risks

| Severity | Finding | Details / Mitigation |
| --- | --- | --- |
| **HIGH (Build-Time Transitive)** | `postcss <=8.5.17` via `next@15.5.31` | Advisories: `GHSA-6g55-p6wh-862q` (CVSS 7.5), `GHSA-r28c-9q8g-f849` (CVSS 7.5), `GHSA-qx2v-qp2m-jg93` (CVSS 6.1), `GHSA-fxqj-rqcc-2cmp`. Path traversal / XSS in CSS source-map processing. **Not exposed to untrusted user CSS at runtime**, but upgrade `next` to `16.x` in a planned migration window. |
| **MEDIUM** | `POST /v1/billing/plan` allows direct plan change | Currently allows an org Owner to switch plans (including `enterprise`) without Stripe checkout verification. Must be gated behind verified Stripe Checkout + `STRIPE_WEBHOOK_SECRET` before charging real customers. |
| **MEDIUM** | JWT stored in `localStorage` | Consistent with existing Bearer API architecture (`apps/web/src/lib/api.ts`). Mitigated by short expiry (120 min), `jti` revocation table, `token_version` invalidation, and zero `dangerouslySetInnerHTML`. Moving to `HttpOnly; Secure; SameSite=Lax` cookies + CSRF token is recommended for enterprise tier. |
| **MEDIUM** | In-memory rate limiter is per-process | Fine for single-process deployment; switch to Redis-backed distributed rate limiting before scaling horizontally across multiple API replicas. |
| **MEDIUM** | Email verification token passed as query param | `POST /v1/auth/verify-email?token=...` may appear in proxy/access logs. Prefer passing `token` in JSON request body in next API version. |
| **LOW** | Firebase token revocation check (`check_revoked=True`) | Requires `FIREBASE_CREDENTIALS_PATH` service-account JSON. Without it, Google RS256 public-cert verification checks signature, expiry, `aud`, and `iss`, but not instant server-side revocation. |
| **LOW** | Missing `Content-Security-Policy` header | Security headers `nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`, and prod `HSTS` are active. Add tuned CSP header at reverse-proxy / CDN level after validating Firebase Auth & reCAPTCHA origins (`https://www.google.com`, `https://www.gstatic.com`, `https://*.firebaseapp.com`). |

---

## 4. Security Controls Verified
- **Password Hashing:** `scrypt` (`N=16384, r=8, p=1, dklen=32`) with random 16-byte salt and constant-time `hmac.compare_digest`.
- **JWT Security:** Signed HS256 with `iss="futurescape-api"`, `jti` revocation on logout, `token_version` bump on password reset/account disable, 64-char secret in `.env`.
- **Multi-Tenant Isolation & RBAC:** `get_auth_context()` resolves organization strictly from active DB membership; spoofing `X-Organization-Id` returns `403 TENANT_ACCESS_DENIED`. Verified by automated tests.
- **SSRF Protection:** Webhook creation rejects `http://`, `localhost`, loopback, link-local (`169.254.169.254`), and private RFC1918 IP addresses.
- **AI Security (OWASP GenAI):** Prompt-injection pattern detector blocks override/exfiltration prompts in both Copilot and AI Co-Founder; PII redaction (`email`, `phone`, `SSN`, `card`) enabled by default per org.
- **CSV Formula Injection:** `sanitize_csv_cell()` prefixes `=`, `+`, `-`, `@`, `\t`, `\r` with `'`.
- **Git Secret Hygiene:** `.gitignore` excludes `.env`, `.env.local`, `*.pem`, `*.key`, `firebase-service-account.json`, `data/`, `*.db*`.
