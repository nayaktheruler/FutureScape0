# Futurescape — Architectural Decision Records (DECISIONS.md)

## ADR-001: Modular Monolith + Isolated Worker
- **Status:** Accepted
- **Context:** Solo/early-stage team needs fast iteration, strong tenant boundaries, and clear extraction paths without distributed systems overhead.
- **Decision:** Build `apps/api` as a FastAPI modular monolith with clean domain services, paired with a separate `apps/worker` process consuming jobs from Redis (with a DB-backed queue fallback for local Windows/no-Docker development).

## ADR-002: PostgreSQL Production + SQLite WAL Local Dev Fallback
- **Status:** Accepted
- **Context:** Local development environment lacks Docker and PostgreSQL.
- **Decision:** Use SQLAlchemy 2.0 ORM and portable column types (JSON, String UUIDs, DateTime UTC) with Alembic migrations. Default to PostgreSQL in `docker-compose.yml` and `.env.example`, and seamlessly support SQLite WAL with `PRAGMA foreign_keys = ON` when `DATABASE_URL` starts with `sqlite:`.

## ADR-003: Safe AST Expression Evaluator (No `eval`/`exec`)
- **Status:** Accepted
- **Context:** Models require editable formulas without exposing the server to remote code execution.
- **Decision:** Implement a strict `ast`-based whitelist parser and evaluator in `app/engine/safe_parser.py` supporting numeric constants, variable identifiers, arithmetic/comparison operators, and a curated math function table. Reject all imports, calls outside whitelist, attribute access, comprehensions, and lambdas.

## ADR-004: Dual Auth Path (Local Signed JWT + Firebase Admin Verification)
- **Status:** Accepted
- **Context:** Roadmap recommends Firebase Authentication for production while local development requires immediate offline testing without cloud credentials.
- **Decision:** Implement full email/password auth with `scrypt` password hashing, signed JWTs with `jti` revocation and `token_version`, TOTP MFA, verification/reset tokens, AND a server-side Firebase ID token verification endpoint (`/v1/auth/firebase`) enabled when Firebase credentials are configured.

## ADR-005: Deterministic + Tool-Grounded AI Copilot with Offline Mode
- **Status:** Accepted
- **Context:** Core product principle forbids AI from fabricating numbers, and external LLM keys may not be configured.
- **Decision:** Build a provider-agnostic copilot abstraction supporting OpenAI/Gemini/Anthropic when keys are configured AND a reliable deterministic rule-based local provider that executes the exact same allowlisted typed tools (`profile_dataset`, `draft_model_spec`, `validate_model`, `suggest_scenarios`, `run_simulation`, `explain_run`, `create_decision_brief`) so every AI workflow works accurately out-of-the-box.

## ADR-006: Python 3.11 Virtual Environment
- **Status:** Accepted
- **Context:** Host has Python 3.15 (default) and Python 3.11. Scientific wheels (`numpy`, `pandas`, `scipy`) are mature and fast on Python 3.11.
- **Decision:** Create `apps/api/.venv` using `py -3.11 -m venv .venv`.

## ADR-007: Recharts + React Flow for Analytical UI
- **Status:** Accepted
- **Context:** Need responsive, accessible, React 19-compatible interactive charts (time-series, confidence bands, histograms, tornado charts) and node-edge dependency graphs.
- **Decision:** Use `recharts` for analytical visualizations and `@xyflow/react` (React Flow) for the Scenario Control Room dependency graph canvas.
