# Elite Blueprint — TopStep AI Trader (Step 3 fusion)

**Status:** design locked; implementation is partial — **STAGING-READY**.
See `_extraction_reports/STEP3_COMPLETE.md` for per-module status.

---

## A. System diagram

```
                ┌─────────────────────────────────────────────┐
                │     Next.js 14 UI (app/ui/)                 │
                │  login · dashboard · agents · strategies ·  │
                │  backtest · risk · execution · ml · settings│
                │  (Tailwind + shadcn/ui, dark-locked)        │
                └──────────────────┬──────────────────────────┘
                                   │  HTTPS + JWT
                                   │  WSS for streaming
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│  FastAPI API Gateway (app/services/api_gateway/)                      │
│  CORS · CSP · HSTS · CSRF · request-id · structured log · rate-limit │
│  /health/{live,ready,deep} · /docs (auth-gated in prod)               │
│  /ws/{market,orders,agents,risk}                                      │
└─────┬────────────┬────────────┬────────────┬────────────┬────────────┘
      │            │            │            │            │
      ▼            ▼            ▼            ▼            ▼
┌─────────┐ ┌─────────┐ ┌───────────┐ ┌──────────┐ ┌──────────┐
│  Auth   │ │Strategy │ │  Risk     │ │Execution │ │  Agent   │
│  JWT    │ │ service │ │ (SUPREME) │ │ service  │ │  service │
│  MFA    │ │         │ │ TDD / MLL │ │  paper · │ │ LangGraph│
│  Vault  │ │         │ │ Consis.   │ │  Trado.  │ │ enescingoz│
│  RBAC   │ │         │ │ Pre-trade │ │          │ │  fusion  │
└────┬────┘ └────┬────┘ └─────┬─────┘ └─────┬────┘ └────┬─────┘
     │          │            │              │            │
     └──────────┴────────────┼──────────────┴────────────┘
                             │
                             ▼
              ┌──────────────────────────────┐
              │   Redis Streams (message bus)│
              │   + Redis cache + rate-limit │
              └──────────────────────────────┘
                             │
                             ▼
         ┌────────────────────────────────────────┐
         │  Persistence                            │
         │  PostgreSQL 16 + TimescaleDB + pgvector │
         │  users / sessions / api_keys_encrypted  │
         │  accounts / strategies / agent_decisions│
         │  orders / fills / positions / pnl       │
         │  risk_events / topstep_compliance_log   │
         │  agent_memory(pgvector) / audit_events  │
         │  market_data_* (TimescaleDB hypertable) │
         └────────────────────────────────────────┘

      ┌────────────────────── Observability ──────────────────────┐
      │ structlog · OpenTelemetry · Sentry · JSONL audit · Caddy  │
      └────────────────────────────────────────────────────────────┘
```

## B. Service boundaries

| Service | Responsibility |
|---|---|
| api_gateway | HTTP entrypoint, middleware, WS fan-out, health |
| auth | Users / sessions / MFA / API-key vault (AES-256-GCM) / RBAC |
| strategy | Wraps Step-1/2 engine, exposes strategy CRUD + backtest |
| risk | **SUPREME** — wraps topstep_rules, kill_switch, pre_trade_simulator |
| execution | Order routing — paper simulator (ready) + Tradovate / Rithmic (scoped) |
| data | OHLCV + tick ingest, bar cache, news + fundamentals |
| ml | Inference (Kronos, DRL) + training orchestration |
| agents | enescingoz fusion — LangGraph with Analysts × 4, Researchers × 2, Debators × 3, Trader, Managers × 2 |
| notifications | Telegram / Discord / email / dashboard push |

## C. Data contracts (authoritative Pydantic models)

All inter-service payloads validate through Pydantic v2 models in
`app/contracts/`. Key contracts:

```python
class LoginCredentials(BaseModel):
    email: EmailStr
    password: SecretStr
    mfa_code: str | None = None

class TokenPair(BaseModel):
    access_token: str; refresh_token: str; token_type: Literal["bearer"] = "bearer"
    expires_in_seconds: int

class EncryptedApiKey(BaseModel):
    id: UUID; account_id: UUID; broker: Literal["tradovate","rithmic","ninjatrader","topstepx"]
    nonce_b64: str; ciphertext_b64: str; auth_tag_b64: str
    created_at: datetime; rotated_at: datetime | None = None

class AgentDecision(BaseModel):
    run_id: UUID; symbol: str
    direction: Literal["long","short","flat","hold"]
    confidence: Decimal; target_size_contracts: int
    rationale: str; risk_flags: list[str]; timeframe_minutes: int
    debate_transcript_id: UUID | None; emitted_at: datetime

class OrderIntent(BaseModel):  # strategy + agent both emit these
    run_id: UUID; symbol: str; direction: Literal["long","short"]
    contracts: int; entry_price: Decimal
    stop_ticks: int; take_profit_ticks: int
    source: Literal["strategy","agent","manual","ensemble"]
    emitted_at: datetime

class PreTradeVerdict(BaseModel):
    approved: bool; intent: OrderIntent
    projected_equity_on_stop: Decimal; projected_risk_dollars: Decimal
    tdd_breach_projected: bool; mll_breach_projected: bool
    consistency_violation_projected: bool; vetoes: list[str]
    evaluated_at: datetime
```

## D. Async event flow — single trade

```
UI signal OR Agent decision
    ↓ (POST /orders/intent)
OrderIntent validated (Pydantic)
    ↓
Auth middleware → RBAC check (role=trader or admin)
    ↓
Risk Service.pre_trade_check(intent) = PreTradeVerdict
    │ (composes Step-1 TDD/MLL/Consistency + Step-2 PreTradeSimulator)
    ↓ approved?
      NO → audit_events.insert(kind=risk_veto) → WS push /ws/risk → reject
      YES ↓
Kill Switch state check (ARMED?)
    ↓ yes
Execution Service.submit(intent)
    │ paper simulator (now) or live broker client (staged)
    ↓
Fill event → orders / fills / positions tables
    ↓
P&L snapshot → pnl_snapshots (TimescaleDB)
    ↓
TDD ledger.update_equity(equity) → topstep_compliance_log
    ↓
Redis Streams publish → WS fan-out → /ws/orders + /ws/risk
    ↓
Dashboard UI reconciles (TanStack Query + Zustand)
```

## E. Tech stack lock

| Concern | Lock |
|---|---|
| Python | 3.11+ (tested 3.14) |
| Backend | FastAPI 0.115+ · Uvicorn · Pydantic v2.7+ · asyncio + anyio |
| Message bus | **Redis Streams** (simple, Windows-friendly, already a Redis client dep) |
| Task queue | **ARQ** (picked over Celery — ARQ is asyncio-native + lighter than Celery; Celery's broker/result backend story is heavier than we need) |
| Cache | Redis |
| DB | PostgreSQL 16 + TimescaleDB + pgvector |
| ORM | SQLAlchemy 2.0 async + asyncpg |
| Migrations | Alembic (async) |
| Frontend | Next.js 14 App Router · TS strict · Tailwind · shadcn/ui · TanStack Query · Zustand · Recharts + lightweight-charts · next-themes |
| Auth | JWT HS256 (access 15m, refresh 7d, rotation) · python-jose · passlib[bcrypt] |
| MFA | pyotp (TOTP) |
| Secrets | AES-256-GCM via `cryptography`; master key env-driven |
| Rate limit | slowapi |
| LLM | LangGraph primary · LangChain adapters · Anthropic primary / OpenAI fallback |
| Logging | structlog JSON |
| Tracing | OpenTelemetry (OTLP exporter optional) |
| Errors | Sentry (optional, `SENTRY_DSN`) |
| Containers | Docker + docker-compose · Caddy auto-TLS in prod |
| CI/CD | GitHub Actions — `ci.yml`, `security.yml`, `deploy.yml` |

**Rationale for ARQ over Celery:** Celery's feature set (chords / canvas / 200+ workers) is overkill. ARQ uses the Redis we already run, is asyncio-native, and its scheduler surface fits our "refresh bars every N seconds, retrain every N hours, run reflection after each trade" pattern with no friction.

## F. Threat model (OWASP Top 10 mapping)

Full table in `docs/architecture/OWASP_COMPLIANCE.md`. Summary:

| OWASP category | Control + where |
|---|---|
| A01 Broken Access Control | RBAC + route guards + admin-only endpoints · `auth/rbac.py` |
| A02 Cryptographic Failures | Bcrypt passwords, AES-256-GCM key vault, TLS enforced, HSTS · `auth/vault.py` |
| A03 Injection | Pydantic everywhere + SQLAlchemy parametrised queries · model layer |
| A04 Insecure Design | TopStep risk supremacy; kill-switch with MFA reset · `risk/kill_switch/` |
| A05 Security Misconfig | Pydantic `Settings` with required-fields enforcement; `docker-compose.prod.yml` hardened · `settings.py` |
| A06 Vulnerable Components | pip-audit + npm audit + Trivy in CI · `.github/workflows/security.yml` |
| A07 Auth Failures | Rate-limit login, refresh rotation, lockout on failures, MFA · `auth/routes.py` |
| A08 Integrity Failures | Signed JWT, detect-secrets, image pinning, Alembic checksums · pre-commit |
| A09 Logging Failures | structlog + append-only audit JSONL + compliance log · `compliance/` |
| A10 SSRF | No user-controlled URL fetch paths; external APIs have allow-list · `data/external/` |

## G. Integration map — enescingoz → existing engine

```
existing app/core/engine.py (Step 2 backtest engine)
       │
       ├── ingests Signal from:
       │   ├── strategies/* (Step 1 patterns + new user strategies)
       │   ├── ml/ensemble/meta_controller.py (Step 3 scope)
       │   └── app/services/agents/ (THIS step — enescingoz fusion)
       │
       ├── every Signal becomes an OrderIntent
       │
       └── every OrderIntent is vetted by
           app/services/risk/ which composes
           risk/topstep_rules/{trailing_drawdown,lifetime_mll,consistency}
           + app/core/pre_trade_simulator.PreTradeSimulator
           + risk/kill_switch/unified_kill_switch.UnifiedKillSwitch
```

enescingoz agents run inside `app/services/agents/graph.py` (LangGraph
StateGraph). Each node is a Pydantic-typed function. The graph's **only**
output is an `AgentDecision`, which the agent service wraps as an
`OrderIntent` and POSTs to the risk service — the same contract a
rule-based strategy uses. **No special-casing** for LLM agents at the risk
boundary: compliance is source-agnostic.

---

## Scope reality — what this blueprint commits vs. what this session ships

This blueprint is the **complete target design**. The current session ships
a scoped, production-quality subset of the backend (auth + vault + gateway +
data contracts + settings), deployment scaffolding (Dockerfiles +
docker-compose + CI), security docs (OWASP mapping + runbooks), and a
representative frontend scaffold. Items explicitly Step-4 scope are marked
in `STEP3_COMPLETE.md`.
