# Futurescape — Known Issues & External Blockers

**Last Updated:** 2026-12-26

---

## 1. External Configuration / Console Blockers (Cannot Be Fixed in Code)

| # | Area | Issue | Required Action |
| --- | --- | --- | --- |
| 1 | **Firebase Phone OTP** | Clicking **Send 6-digit SMS OTP** returns `auth/operation-not-allowed` (`Enable this sign-in provider in Firebase Console`). | In Firebase Console → **`futurescape-74116`** → **Authentication → Sign-in method → Phone → Enable**. Optionally add test phone numbers for dev testing without SMS billing, and enable Blaze plan + SMS region policy for real SMS. |
| 2 | **Firebase Admin SDK Revocation** | `FIREBASE_CREDENTIALS_PATH` is empty in `.env`. Backend verifies RS256 signatures/expiry/`aud`/`iss` via Google public certs, which works, but skips `check_revoked=True`. | Download a service-account JSON file and set `FIREBASE_CREDENTIALS_PATH` in root `.env` (never commit to Git). |
| 3 | **AWS S3 Private Bucket** | `AWS_S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` are empty; app uses local private filesystem storage. | Provision private S3 bucket and populate env vars in `.env`. |
| 4 | **Redis Queue & Distributed Rate Limiting** | `REDIS_URL` is empty; app uses single-process sync/DB-poll fallback and in-memory rate limiting. | Configure Redis 7 in staging/production before scaling past 1 API replica. |
| 5 | **Stock Market Data Providers** | `TWELVEDATA_API_KEY`, `ALPHAVANTAGE_API_KEY`, `TRUEDATA_API_KEY` are empty; `/stocks` honestly displays `provider_not_configured`. | Obtain a commercially licensed API key (do **not** use NSE MCP commercially). |
| 6 | **Stripe Webhook Secret** | `STRIPE_SECRET_KEY` is configured, while `STRIPE_WEBHOOK_SECRET` (`whsec_...`) is missing from `.env`. | Configure Stripe webhook endpoint and set `STRIPE_WEBHOOK_SECRET`. Gate `/v1/billing/plan` behind Stripe Checkout before live billing. |

---

## 2. Known Code / Dependency / Environment Issues

| # | Severity | Issue | Impact & Mitigation |
| --- | --- | --- | --- |
| 1 | **HIGH (Build-Time)** | `npm audit` flags `postcss <=8.5.17` transitive inside `next@15.5.31` (`GHSA-6g55-p6wh-862q`, `GHSA-r28c-9q8g-f849`). | Build-time CSS source-map advisory; not exposed to untrusted user input at runtime. Fix requires major upgrade to `next@16.5.3` in a dedicated upgrade branch. |
| 2 | **MEDIUM** | **60 legacy orphan FK rows** in `data/futurescape.db` referencing deleted test org `6d27518f-f9de-4b57-a6ec-dcc0af9df86c`. | Does not affect any active org or user (all 3 active orgs and 4 users are intact). Left untouched to honor strict non-deletion rule; safe cleanup SQL documented in `BACKUP_AND_RECOVERY.md`. |
| 3 | **MEDIUM** | Local port `3000` occupied by an unrelated app (`D:\AI-for-Bharat-main`). | `scripts/dev.mjs` automatically falls back to `http://localhost:3001`, which is allowlisted in `CORS_ORIGINS`. |
| 4 | **MEDIUM** | Multiple lockfiles (`D:\Futurescape\package-lock.json` and `D:\Futurescape\apps\web\package-lock.json`). | Next.js logs a harmless workspace-root inference warning during build/dev. Safe to unify or set `outputFileTracingRoot` in `next.config.ts`. |
| 5 | **MEDIUM** | `POST /v1/billing/plan` permits direct plan switching without Stripe payment verification. | Suitable for local evaluation only; must require verified Stripe checkout webhook in production. |
| 6 | **LOW** | `POST /v1/auth/verify-email` accepts `token` as a query parameter. | Works correctly, but query params may appear in reverse-proxy logs. Migrate to JSON body parameter in v2 API. |
| 7 | **LOW** | `StarletteDeprecationWarning` in `pytest` (`httpx` vs `httpx2` warning). | Test-client cosmetic warning only; zero runtime impact. |
| 8 | **LOW** | Cold first Monte Carlo call takes `~1.36s` due to lazy NumPy/SciPy import (warm 10k iter takes `35.9ms`). | Pre-warm engine modules at worker startup in production. |
| 9 | **LOW** | Third-party CRM/accounting connectors on `/integrations` (`Google Sheets`, `QuickBooks / Xero`, `Stripe Revenue`, `HubSpot CRM`, `PostgreSQL / Warehouse`). | Intentionally labeled **`Planned`** roadmap items (Phase 4) — not yet implemented. |
| 10 | **LOW** | No Playwright browser E2E suite yet in CI. | Backend pytest (26 tests), production build (27 routes), and live HTTP route smoke checks all pass. Add Playwright for automated interactive UI regression testing. |
