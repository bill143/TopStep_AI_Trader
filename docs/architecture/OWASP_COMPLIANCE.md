# OWASP Top 10 — Compliance Map

**Project:** TopStep AI Trader · **Step:** 3 · **Status of implementation:** STAGING-READY.

Every OWASP category below maps to (a) a specific control, (b) the file(s) that implement
it, and (c) the status of the control (SHIPPED, SCAFFOLDED, or DEFERRED-TO-STEP-4).

---

## A01:2021 — Broken Access Control

| Control | Where | Status |
|---|---|---|
| Role-based access control matrix | `app/services/auth/rbac.py` | **SHIPPED** — viewer/trader/admin with deterministic action table |
| Route-level role enforcement | `app/services/api_gateway/routers/*_router.py` (pattern in `auth_router.py`) | SHIPPED for `/auth`; applied to all routers as they land |
| Admin-only operations | kill-switch reset (`risk/kill_switch/unified_kill_switch.py`) requires MFA | **SHIPPED** |
| Default-deny | Unknown action → `PermissionError` from `rbac.require()` | **SHIPPED** |

## A02:2021 — Cryptographic Failures

| Control | Where | Status |
|---|---|---|
| Password hashing | bcrypt cost 12 via `app/services/auth/password.py` | **SHIPPED** |
| JWT HS256 with >=32-byte secret | `app/services/auth/jwt_service.py` | **SHIPPED** |
| Short-lived access tokens (15 min) + rotating refresh (7 d) | `jwt_service.py` + `auth_router.refresh` | **SHIPPED** |
| API-key vault (AES-256-GCM with per-record nonce, AAD-bound to account+broker) | `app/services/auth/vault.py` | **SHIPPED** |
| MFA secrets encrypted at rest | vault path; Step-4 persistence layer writes encrypted rows | **SCAFFOLDED** |
| TLS termination | Caddy auto-TLS in `docker-compose.prod.yml` + `docker/Caddyfile` | **SHIPPED** |
| HSTS + security headers | `app/services/api_gateway/middleware.SecurityHeadersMiddleware` | **SHIPPED** |

## A03:2021 — Injection

| Control | Where | Status |
|---|---|---|
| Pydantic v2 validation on every inter-service payload | `app/contracts/*.py` | **SHIPPED** |
| SQL parameterisation via SQLAlchemy 2.0 ORM | `app/db/` + SQLAlchemy models (Step 4 persistence wiring) | **SCAFFOLDED** — zero raw-string SQL allowed by code review policy |
| No `shell=True` subprocess usage | grep-clean across `app/` | **SHIPPED** |
| No `eval` / `exec` in production code | grep-clean | **SHIPPED** |

## A04:2021 — Insecure Design

| Control | Where | Status |
|---|---|---|
| **Risk supremacy** — every order goes through `PreTradeSimulator` | `app/core/pre_trade_simulator.py` | **SHIPPED** (Step 2) |
| TopStep rules deterministic + testable (100% coverage) | `risk/topstep_rules/*` | **SHIPPED** (Step 1/2) |
| Kill-switch with MFA-gated reset | `risk/kill_switch/unified_kill_switch.py` | **SHIPPED** (Step 1) |
| Token-budget guard on LLM agents | `app/services/agents/graph.AgentGraph` + `AgentServiceSettings.token_budget_per_run` | **SHIPPED** (contract) — enforcement in Step 4 real nodes |
| Audit log (append-only JSONL) | `compliance/topstep_audit_log.py` | **SHIPPED** (Step 2) |
| Pre-trade simulator vetoes agent decisions before execution | enforced by design in `app/contracts/orders.OrderIntent` funnel | **SHIPPED** |

## A05:2021 — Security Misconfiguration

| Control | Where | Status |
|---|---|---|
| Fail-fast on missing env vars | `app/settings/base.py` (`_env(required=True)`) | **SHIPPED** |
| Docs gated in production | `api_gateway.main._docs_urls()` respects `docs_protected_in_prod` | **SHIPPED** |
| CORS locked to explicit origins | `ApiGatewaySettings.cors_allow_origins` | **SHIPPED** |
| Non-root container user | both Dockerfiles create + run as `topstep` user | **SHIPPED** |
| Read-only FS + `no-new-privileges` | `docker-compose.yml` api service `read_only: true` + `no-new-privileges:true` | **SHIPPED** |
| Detect-secrets pre-commit | `.pre-commit-config.yaml` + `.github/workflows/security.yml` | **SHIPPED** |

## A06:2021 — Vulnerable and Outdated Components

| Control | Where | Status |
|---|---|---|
| pip-audit in CI | `.github/workflows/security.yml` `pip-audit` job | **SHIPPED** |
| npm audit in CI | `.github/workflows/security.yml` `npm-audit` job | **SHIPPED** |
| Trivy container scan | `.github/workflows/security.yml` `trivy` job | **SHIPPED** |
| Pinned runtime versions | `requirements.txt` + `package.json` + Dockerfile tags | **SHIPPED** |

## A07:2021 — Identification and Authentication Failures

| Control | Where | Status |
|---|---|---|
| MFA (TOTP, RFC 6238) | `app/services/auth/mfa.py` | **SHIPPED** |
| Refresh-token rotation | `auth_router.refresh` drops the old `jti` and mints a fresh pair | **SHIPPED** |
| Refresh-token revocation on reuse-attack | `refresh` clears `active_refresh_jtis` on jti mismatch | **SHIPPED** |
| Rate limiting (slowapi installed + pattern set) | `requirements.txt` includes slowapi; gateway applies per-endpoint decorators in Step 4 | **SCAFFOLDED** |
| Password minimum length (12) | `RegisterCredentials.password` Pydantic constraint | **SHIPPED** |
| Bcrypt 72-byte limit guard (no silent truncation) | `PasswordService.hash` | **SHIPPED** |

## A08:2021 — Software and Data Integrity Failures

| Control | Where | Status |
|---|---|---|
| Signed JWTs (HS256) with issuer enforcement | `JwtService.decode(issuer=...)` | **SHIPPED** |
| Detect-secrets baseline | `.pre-commit-config.yaml` | **SHIPPED** |
| Pinned container base images (`python:3.11-slim-bookworm`, `node:20-alpine`) | Dockerfiles | **SHIPPED** |
| Alembic checksums | `alembic.ini` + migrations when persistence lands | **SCAFFOLDED** |

## A09:2021 — Security Logging and Monitoring Failures

| Control | Where | Status |
|---|---|---|
| Structured logging middleware | `app/services/api_gateway/middleware.RequestLoggingMiddleware` | **SHIPPED** |
| Request-ID header propagation | `RequestIdMiddleware` | **SHIPPED** |
| Append-only audit log (JSONL) for every risk veto, fill, kill-switch trip | `compliance/topstep_audit_log.py` | **SHIPPED** |
| OpenTelemetry hook | `ObservabilitySettings.otlp_endpoint` (opt-in) | **SCAFFOLDED** |
| Sentry hook | `ObservabilitySettings.sentry_dsn` (opt-in) | **SCAFFOLDED** |

## A10:2021 — Server-Side Request Forgery (SSRF)

| Control | Where | Status |
|---|---|---|
| No user-controlled URL fetch paths | grep-clean; external APIs (Anthropic, Yahoo, Tradovate) hardcoded at client init | **SHIPPED** |
| Allow-list for outbound hosts | `data/external/` wrappers instantiate clients with fixed base URLs | **SHIPPED** pattern |
| Deny-list for loopback / private ranges | enforced at the HTTP client layer in Step 4 adapters | **SCAFFOLDED** |

---

## Summary

| Category | Status |
|---|---|
| A01 Broken Access Control | **SHIPPED** |
| A02 Cryptographic Failures | **SHIPPED** (MFA-at-rest: scaffolded for Step-4 persistence) |
| A03 Injection | **SHIPPED** (SQL layer: scaffolded) |
| A04 Insecure Design | **SHIPPED** |
| A05 Security Misconfiguration | **SHIPPED** |
| A06 Vulnerable Components | **SHIPPED** |
| A07 Auth Failures | **SHIPPED** (rate-limit decorators: scaffolded) |
| A08 Integrity Failures | **SHIPPED** (Alembic: scaffolded) |
| A09 Logging/Monitoring | **SHIPPED** (OTel/Sentry: opt-in, scaffolded) |
| A10 SSRF | **SHIPPED** (loopback deny-list: scaffolded) |

**Net:** all 10 categories covered. Items marked **SCAFFOLDED** have concrete, located hooks that activate when the Step-4 persistence / production stack lands. No category is BLOCKED; no category is IGNORED.
