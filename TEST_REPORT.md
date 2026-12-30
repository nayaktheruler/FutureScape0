# Futurescape — Test Report

**Test Date:** 2026-12-26  
**Environment:** Windows, Python `3.11.9` (`apps/api/.venv`), Node `v26.13.0`, Next.js `15.5.31`, SQLite WAL

---

## 1. Automated Backend Suite (`pytest`)
**Command:** `d:\Futurescape\apps\api\.venv\Scripts\python.exe -m pytest d:\Futurescape\apps\api\tests\test_futurescape.py -v`  
**Result:** **26 PASSED, 0 FAILED, 1 deprecation warning (`StarletteDeprecationWarning`) in 9.04s**

| # | Test Case | Category | Status |
| --- | --- | --- | --- |
| 1 | `test_safe_parser_valid_math` | Engine / Math | PASSED |
| 2–9 | `test_safe_parser_blocks_attacks` (8 attack vectors: `__import__`, `eval`, `exec`, `open`, `lambda`, `__class__`, `2**1000`, unknown var) | Security / Sandbox | PASSED |
| 10 | `test_deterministic_accounting_identities` | Engine / Math | PASSED |
| 11 | `test_deterministic_rejects_invalid_inputs` | Validation | PASSED |
| 12 | `test_monte_carlo_seed_reproducibility` | Engine / Reproducibility | PASSED |
| 13 | `test_monte_carlo_correlated_inputs` | Engine / Statistics | PASSED |
| 14 | `test_sensitivity_sweep_and_explain_delta` | Engine / Explainability | PASSED |
| 15 | `test_model_validator_detects_cycles_and_missing_refs` | Validation | PASSED |
| 16 | `test_actuals_calibration` | Engine / Calibration | PASSED |
| 17 | `test_csv_formula_injection_protection` | Security | PASSED |
| 18 | `test_upload_validation` | Security / File Upload | PASSED |
| 19 | `test_ssrf_url_validation` | Security / SSRF | PASSED |
| 20 | `test_cross_tenant_isolation_and_rbac` (incl. signup, upload, confirm, malicious upload, run idempotency, CSV/PDF export, prompt injection block, copilot, logout revocation) | E2E / Multi-Tenant / RBAC | PASSED |
| 21 | `test_demo_tenant_seeded_with_real_runs` | E2E / Demo | PASSED |
| 22 | `test_firebase_auth_rejects_forged_and_mismatched_claims` | Auth / Firebase | PASSED |
| 23 | `test_firebase_phone_otp_signup_dedupe_org_and_link_conflict` | Auth / Firebase Phone OTP | PASSED |
| 24 | `test_firebase_auth_unconfigured_returns_501` | Auth / Firebase | PASSED |
| 25 | `test_security_hardening_helpers` (`validate_http_url`, `sanitize_download_filename`, `SlidingWindowRateLimiter` pruning) | Security / Reliability | PASSED |
| 26 | `test_full_module_endpoints_and_security_controls` (Health, metrics auth, API key scopes, SSRF webhook, survival, hiring, what-if, digital twin, warnings, markets, competitor XSS block, co-founder injection block, viability PDF, ML upload validation/consent, stock directory/watchlist/alerts CRUD, batched `list_projects`) | Integration / All Modules | PASSED |

---

## 2. Production Build Verification (`next build`)
**Command:** `Set-Location d:\Futurescape\apps\web; npm run build`  
**Result:** **PASSED (0 errors, 27/27 static & dynamic routes generated, compiled in 8.8s)**  
- Shared First Load JS: `103 kB`
- Heaviest route: `/studio` (`57.9 kB` page, `179 kB` first load) due to `@xyflow/react` graph canvas.
- Warning noted: multiple lockfiles (`D:\Futurescape\package-lock.json` and `D:\Futurescape\apps\web\package-lock.json`).

---

## 3. Live Full-Stack Verification (`npm run dev`)
- **Backend API (`http://127.0.0.1:8000/api/health`):** HTTP `200`, `backend_status: Connected`, `database_status: Connected` (SQLite), `redis_status: Disconnected`, `s3_status: Disconnected`.
- **Frontend (`http://localhost:3001` — port `3000` occupied by unrelated local app):** **22/22 tested routes returned HTTP `200` with zero `__next_error__` overlays:** `/`, `/login`, `/signup`, `/overview`, `/cofounder`, `/viability`, `/stocks`, `/survival`, `/digital-twin`, `/intelligence`, `/projects`, `/studio`, `/comparison`, `/scenarios`, `/data-sources`, `/models`, `/reports`, `/integrations`, `/team`, `/audit`, `/billing`, `/settings`.
- **Forged Firebase Token Check:** `POST /v1/auth/firebase` returned HTTP `401 FIREBASE_INVALID_TOKEN` (`MalformedError`).
- **Demo Session Check:** `POST /v1/auth/demo-session` returned HTTP `200` (`demo@futurescape.local`, `orgs=1`).
- **Live Telemetry Check:** `GET /v1/health/metrics` reported `96` requests, `0.0%` error rate (`96` 2xx responses), avg latency `20.3 ms`, P95 `79.0 ms`.

---

## 4. Database Backup & Restore Verification
- **Atomic Backup (`scripts/backup_db.py backup`):** Created `data/backups/futurescape-20261226T083542Z.db` (`950,272` bytes, SHA-256 `bb247937642b5c20fb0247fc0a546867667eb934ecf23d3d36c56a94233939a6`).
- **Checksum Verification:** `checksum_match: true`, SQLite `integrity_check: ok`, `50` tables, `275` rows.
- **Restore Test (to temp file):** Successfully restored and verified identical table count (`50`), row count (`275`), and `integrity_check: ok`. Live DB was never overwritten or altered.
- **Legacy Integrity Finding:** Both live DB and backup report `60` pre-existing foreign-key violations belonging solely to a deleted legacy test organization (`6d27518f-f9de-4b57-a6ec-dcc0af9df86c`). All 3 active organizations and 4 users are intact.

---

## 5. Untested / Blocked External Flows (Honest Disclosure)
| Flow | Status | Reason |
| --- | --- | --- |
| Live Firebase Phone SMS OTP delivery | **Blocked externally** | Firebase project `futurescape-74116` returns `auth/operation-not-allowed` until **Phone** sign-in provider (and test phone numbers / billing) are enabled in Firebase Console. |
| Interactive Google OAuth popup sign-in | **Not automated** | Requires interactive user browser sign-in against Google account. |
| Live AWS S3 upload/download/delete | **Disconnected** | `AWS_S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` are empty in `.env`. Local private storage verified via pytest. |
| Live Redis queue worker | **Disconnected** | `REDIS_URL` is empty in `.env`; local DB-poll / sync fallback active. |
| Live NSE/BSE market quotes | **Disconnected** | `TWELVEDATA_API_KEY`, `ALPHAVANTAGE_API_KEY`, `TRUEDATA_API_KEY` are empty in `.env`. Returns honest `provider_not_configured` (zero fake data). |
| Stripe webhook signature verification | **Pending config** | `STRIPE_WEBHOOK_SECRET` (`whsec_...`) is not yet configured in `.env`. |
| Playwright browser E2E automation | **Not installed** | Recommend adding Playwright in CI for interactive click-through regression tests. |
