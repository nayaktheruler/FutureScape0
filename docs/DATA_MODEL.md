# Futurescape — Data Model

All tenant-owned tables include `organization_id` with foreign keys and composite indexes. Production deployments run on PostgreSQL (with optional Row-Level Security as defense-in-depth alongside backend authorization). Local development supports SQLite with WAL mode and enforced foreign keys (`PRAGMA foreign_keys = ON`).

## Relational Entities

| Table | Purpose | Tenant Scoped |
|---|---|---|
| `users` | Verified user identity (`id`, `email`, `password_hash`, `firebase_uid`, `full_name`, `email_verified`, `mfa_enabled`, `mfa_secret`, `token_version`, `is_active`) | Global |
| `organizations` | Tenant workspace (`name`, `slug`, `industry`, `company_size`, `currency`, `timezone`, `default_horizon_months`, `is_demo`, `retention_days`, `ai_external_consent`, `ai_redact_pii`) | Root |
| `roles` | Seeded RBAC role definitions (`owner`, `admin`, `model_builder`, `analyst`, `viewer`, `auditor`) | Global |
| `permissions` | Fine-grained permission registry (`project:read`, `model:write`, `run:create`, `approval:decide`, `audit:read`, etc.) | Global |
| `organization_members` | User membership and role assignment within an organization | Yes |
| `invitations` | Invite-only org membership tokens (hashed), role, expiry, acceptance status | Yes |
| `projects` | Decision projects (statement, owner, deadline, horizon, currency, success metrics, risk tolerance, confidentiality, status) | Yes |
| `project_members` | Optional project-level access overrides | Yes |
| `datasets` | Logical dataset metadata (name, description, source type, confirmed flag) | Yes |
| `dataset_versions` | Immutable uploaded file versions (random object key, SHA-256 checksum, MIME, row/col counts, schema mapping, confirmed status) | Yes |
| `data_quality_reports` | Profiling results (missing counts, duplicates, outliers, invalid dates, unit issues, warnings, recommended fixes) | Yes |
| `models` | Logical simulation model records (template key, domain, active version) | Yes |
| `model_versions` | Immutable versioned model specs (graph JSON, status: `draft`/`validated`/`published`/`archived`, engine version, checksum) | Yes |
| `model_variables` | Typed nodes (`input`, `parameter`, `variable`, `constraint`, `event`, `output`) with unit, source, default, min/max, missing policy, confidence, formula | Yes |
| `model_edges` | Explicit directed dependency edges between variables | Yes |
| `scenarios` | Named scenario definitions (`baseline`, `optimistic`, `downside`, `stress_test`, `custom`) with overrides & distributions | Yes |
| `scenario_snapshots` | Immutable execution snapshots linking exact model version, dataset version, overrides, constraints, seed, and engine version | Yes |
| `simulation_runs` | Execution lifecycle records (`CREATED` → `SUCCEEDED` / failure paths), idempotency key, logs, progress, artifact key | Yes |
| `simulation_metrics` | Persisted structured scalar KPIs and percentiles (P10, P25, P50, P75, P90, mean, std, breach probability) | Yes |
| `simulation_artifacts` | Private output artifact records (time-series JSON, distribution bins, sensitivity matrix, exported PDF/CSV, revocable share tokens) | Yes |
| `actual_records` | Imported monthly actual performance for Forecast vs Actual calibration and drift detection | Yes |
| `approvals` | Immutable stakeholder approval/rejection decisions tied to project/model/run | Yes |
| `comments` | Collaborative project/scenario/run comments with mentions | Yes |
| `integrations` | External connector configurations (Sheets, ERP, CRM, Warehouse) with secret references | Yes |
| `api_keys` | Scoped, rotatable API keys (stored as SHA-256 hash + prefix only) | Yes |
| `webhook_endpoints` | Registered webhook targets with signing secrets (SSRF-validated URLs) | Yes |
| `audit_events` | Immutable append-only audit trail (actor, org, action, entity type/id, metadata, IP, correlation ID, timestamp) | Yes |
| `subscriptions` | Organization plan tier (`starter`, `professional`, `team`, `enterprise`), limits, status | Yes |
| `usage_records` | Server-recorded usage metering (runs, compute units, datasets, exports, AI tokens) | Yes |
| `notifications` | User/org alerts (run completion, approval requested, drift detected, quota warning) | Yes |
| `revoked_tokens` | Revoked JWT `jti` entries for explicit logout/session invalidation | Global |
| `copilot_logs` | AI copilot provenance logs (provider, model, prompt template version, tool calls, redaction flag, status) | Yes |
| `feedback_items` | In-app customer feedback / support requests | Yes |

## Indexing & Integrity Strategy

- Unique constraints on `(organization_id, slug)`, `(organization_id, idempotency_key)` for runs, and `(organization_id, email)` for active invitations.
- Composite indexes on `(organization_id, project_id, created_at)` for projects, datasets, models, scenarios, runs, and audit events.
- Foreign keys enforce referential integrity and explicit cascade/restrict policies on deletion.
