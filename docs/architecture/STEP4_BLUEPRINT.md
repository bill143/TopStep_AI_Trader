# Step 4 Blueprint — TopStep AI Trader

**Operator:** Bill Asmar
**Author:** Claude Opus 4.7 (1M)
**Date:** 2026-04-21
**Branch target:** `feat/step4-production-grade` (git not initialised in current working copy — noted in STEP4A_COMPLETE.md)

---

## Scope note

This blueprint covers the full Step 4 mission. The **Step 4A** execution in this session ships the persistence foundation, the risk-gated paper execution path, and the first three production LLM nodes. Live broker adapters, the remaining 6 LLM nodes, 9 full UI pages, the ML ensemble, and the extended test battery (48h soak / 500-user load / ZAP active / Playwright E2E) are explicitly scoped to **Step 4B** per the scope-honesty reflex. Every Step 4B item has a concrete home in this document.

---

## 1. Persistence model

Postgres 16 with TimescaleDB 2 + pgvector 0.7. Async SQLAlchemy 2.0 + asyncpg.

### 1.1 ERD (Mermaid)

```mermaid
erDiagram
    users ||--o{ sessions : has
    users ||--o{ api_keys_encrypted : owns
    users ||--o{ audit_events : actor
    users ||--o{ accounts : owns
    accounts ||--|| account_phases : "current phase"
    accounts ||--o{ orders : places
    accounts ||--o{ positions : holds
    accounts ||--o{ pnl_snapshots : records
    accounts ||--o{ risk_events : triggers
    accounts ||--o{ topstep_compliance_log : logs
    accounts ||--o{ agent_decisions : emits
    symbols ||--o{ orders : "traded as"
    symbols ||--o{ market_data_bars : "bars for"
    symbols ||--o{ market_data_ticks : "ticks for"
    symbols ||--o{ kronos_forecasts : "forecast for"
    strategies ||--o{ strategy_params : has
    strategies ||--o{ orders : "originates"
    orders ||--o{ fills : "filled by"
    agent_decisions ||--o{ orders : "drives"
    agent_decisions ||--o{ agent_memory : "reflected into"
    drl_training_runs ||--o{ audit_events : logs
```

### 1.2 Table list

Primary entities (regular tables):

| Table | Purpose | Notes |
|---|---|---|
| `users` | Operator identity | email unique, bcrypt password, role enum |
| `sessions` | JWT refresh records | revocable, TTL-indexed |
| `api_keys_encrypted` | AES-256-GCM broker creds | `nonce`, `ciphertext`, `auth_tag`, AAD=`account_id:broker` |
| `accounts` | TopStep accounts | phase enum (`combine`/`pa`/`funded`), starting balance, TDD, MLL |
| `account_phases` | Phase history | one row per phase transition |
| `symbols` | 16 supported futures + multipliers | tick_size, tick_value, per-symbol commission |
| `strategies` | Named strategy rows | active/paused, persona binding |
| `strategy_params` | Per-strategy key/value config | JSONB |
| `orders` | OrderIntent persistence | FK to account, symbol, strategy, agent_decision |
| `fills` | Execution records | FK to order, kind enum |
| `positions` | Live open positions per account/symbol | updated by fill processor |
| `agent_decisions` | Every agent graph output | source_weights JSON for ensemble |
| `risk_events` | Every risk gate verdict | approved/vetoed, vetoes[] |
| `topstep_compliance_log` | Every TDD/MLL/consistency check | ledger of rule evaluations |
| `audit_events` | Security-relevant actions | actor, action, reason, metadata JSONB |
| `kronos_forecasts` | Every forecast served | accuracy tracked later |
| `drl_training_runs` | FinRL training metadata | hyperparams, reward curve |

Hypertables (TimescaleDB):

| Table | Time column | Chunk interval |
|---|---|---|
| `pnl_snapshots` | `captured_at` | 1 day |
| `market_data_bars` | `bar_time` | 1 day |
| `market_data_ticks` | `tick_time` | 1 hour |

Vector table (pgvector):

| Table | Vector column | Index |
|---|---|---|
| `agent_memory` | `embedding VECTOR(1536)` | IVFFlat, `lists=100`, `vector_cosine_ops` |

### 1.3 Key constraints

- FK on-delete: `sessions` cascade on user delete; `orders` restrict on account delete (audit trail preserved); `fills` cascade on order delete; `api_keys_encrypted` cascade on account delete.
- `users.email` unique (citext).
- `positions` unique on `(account_id, symbol)` (one live position row per account/symbol).
- `orders.client_id` unique per account (idempotency key).
- `topstep_compliance_log` immutable (no UPDATE path).
- `audit_events` append-only (no UPDATE or DELETE paths).

---

## 2. Broker adapter interface

All adapters (paper, Tradovate, Rithmic, NinjaTrader) implement the same ABC. Paper is the default.

```python
class BrokerAdapter(Protocol):
    name: ClassVar[str]
    async def authenticate(self, creds: DecryptedCredentials) -> None: ...
    async def get_account(self) -> BrokerAccountSnapshot: ...
    async def get_positions(self) -> list[BrokerPosition]: ...
    async def get_orders(self) -> list[BrokerOrder]: ...
    async def place_order(self, intent: OrderIntent) -> BrokerOrderAck: ...
    async def cancel_order(self, order_id: UUID) -> BrokerCancelAck: ...
    async def flatten_symbol(self, symbol: str) -> list[BrokerOrderAck]: ...
    async def subscribe_quotes(self, symbols: list[str], cb: QuoteCallback) -> None: ...
    async def disconnect(self) -> None: ...
```

### 2.1 Step 4A deliverables

- **`PaperBroker`** — full simulator with slippage, commissions per symbol, fill latency. Default adapter on startup.
- **Broker interface contract** — live at `app/execution/broker_interface.py`.
- **Order router** — every path (strategy, agent, manual UI) routes through it. Runs TopStep risk gate before forwarding to the selected adapter.

### 2.2 Step 4B deliverables

- `TradovateAdapter` — REST + WS, JWT refresh worker from Step 1 already written.
- `RithmicAdapter` — connect/auth/quote stream first; order placement second.
- `NinjaTraderBridge` — read-only pipe bridge to NT 8 order events.

---

## 3. Agent graph prompt specifications

Each node has SYSTEM_PROMPT, build_user_prompt(context), OUTPUT_SCHEMA (Pydantic). All 9 spec modules ship in Step 4A; 3 nodes ship wired to real LLM calls. The other 6 keep Step-3 heuristics with `# TODO-STEP4B` tags pointing here.

### 3.1 Node roster

| # | Node | Role | Step 4A status |
|---|---|---|---|
| 1 | `market_analyst` | Technical analysis (price action, indicators) | **LLM-wired** |
| 2 | `fundamental_analyst` | Macro, COT, seasonality | Spec only |
| 3 | `news_analyst` | Event impact, blackout awareness | Spec only |
| 4 | `sentiment_analyst` | Internals, VIX, put/call | Spec only |
| 5 | `bull_researcher` | Strongest long case | Spec only |
| 6 | `bear_researcher` | Strongest short case | Spec only |
| 7 | `trader` | Synthesiser → OrderIntent proposal | **LLM-wired** |
| 8 | `risk_manager` (3 personas) | Lewis/Damian/Joe risk debate | Spec only |
| 9 | `portfolio_manager` | Final veto + sizing | **LLM-wired** |

### 3.2 Shared output discipline

Every node emits a Pydantic model; the `trader` and `portfolio_manager` nodes emit an `AgentDecision` (existing contract); others emit `AnalystNote`, `ResearchArgument`, or `RiskVerdict`. Output schemas are enforced via function-calling where supported and Pydantic validation on every response.

### 3.3 Tool system (step 4A)

LLMs can call these tools (function-calling contract):

| Tool | Purpose | Backing |
|---|---|---|
| `get_market_data` | Recent bars + indicators | `market_data_repository` |
| `get_kronos_forecast` | Direction + confidence | stubbed in 4A, live 4B |
| `get_news` | Recent news for symbol | stubbed in 4A, live 4B |
| `get_position` | Current position | `order_repository` |
| `get_topstep_status` | TDD/MLL/consistency snapshot | `risk` service |
| `check_news_blackout` | Is a calendar event active? | `compliance` service |

### 3.4 LLM routing

- **Primary:** Claude (model from `DEEP_THINK_LLM`, default `claude-opus-4-7`).
- **Fallback:** OpenAI (model from `FALLBACK_LLM`).
- **Quick-think:** Claude Haiku (`SENTIMENT_LLM`, `QUICK_THINK_LLM`).
- Retry: exponential backoff, max 3 attempts, 60s total budget per node.
- Token budget per run enforced via `AgentServiceSettings.token_budget_per_run`.
- Every LLM request + response written to `audit_events` with **PII scrubbing** (regex strips email, password fields, auth tokens before logging).

---

## 4. UI page-by-page acceptance criteria

Current state (end of Step 3): `/login` and `/dashboard` functional; other 9 routes are scaffolds. Step 4A leaves the scaffolds in place (the persistence foundation they'll consume is what ships). Step 4B implements each page.

| Page | Acceptance criteria (Step 4B) |
|---|---|
| `/register` | Email + password + strength meter → POST /auth/register → /mfa wizard |
| `/mfa` | TOTP QR + 6-digit input + 10 recovery codes |
| `/agents` | Live graph viz, debate transcripts, memory browser |
| `/strategies` | CRUD + enable/disable + parameter editor |
| `/backtest` | Config form, equity curve, drawdown chart, metrics tearsheet, compare up to 3 runs |
| `/risk` | 3 gauges + pre-trade simulator + compliance log + kill switch |
| `/execution` | Mode toggle (paper/live + MFA), orders/positions/fills, manual order panel |
| `/ml` | Model registry, training runs, Kronos forecast viewer, DRL dashboard |
| `/settings` | Account config, encrypted broker keys, notifications, MFA management |
| `/admin` (admin) | User mgmt, audit log viewer, system status, kill-switch history |

### 4.1 Shared components (Step 4B)

`TopStepGauge`, `EquityCurveChart`, `OrderBookTape`, `AgentFeed`, `PreTradeSimulator`, `KillSwitchButton`, `ForecastOverlay`, `EncryptedKeyInput`, `MFACodeInput`, `DataTable` (virtualised).

### 4.2 WebSocket channels (Step 4B server-side; persistence foundation in Step 4A)

`/ws/market/{symbol}`, `/ws/orders`, `/ws/positions`, `/ws/risk`, `/ws/agents`, `/ws/audit` (admin only).

---

## 5. ML ensemble signal flow

```
  [Agent graph]        [DRL agent]         [Kronos forecast]       [Rule strategy]
  AgentDecision         action vec          direction+conf           signal
         \                 |                      |                    /
          \                |                      |                   /
           \               v                      v                  /
            +--------->  Ensemble Meta-Controller (weighted fusion) <-
                                     |
                         confidence >= threshold ?
                                     |
                                yes  |  no
                                  v     v
                               OrderIntent   HOLD
                                     |
                          [Order router → risk gate → broker adapter]
```

Weights are phase-aware (Combine / PA / Funded). Every fusion decision is written to `agent_decisions` with the `source_weights` JSON capturing the weight each signal contributed. **Full integration = Step 4B** (Kronos + FinRL inference in this project are wrappers around Step-2 clean-room modules that still need runtime plumbing).

---

## 6. Deployment topology

### 6.1 Dev profile (`docker-compose.yml`)

Already live (4/4 healthy):

- `topstep-postgres` (timescaledb-ha:pg16, with pgvector)
- `topstep-redis` (redis:7-alpine)
- `topstep-api` (uvicorn)
- `topstep-ui` (Next.js standalone)

### 6.2 Prod profile (Step 4B — `docker-compose.prod.yml`)

- Adds `caddy` (HTTPS reverse proxy, Let's Encrypt)
- Resource limits on every service
- `SENTRY_DSN` + `OTLP_ENDPOINT` wired to external observability
- Read-only FS on api container, tmpfs for `/tmp`

### 6.3 Jaeger (Step 4B)

Dev-profile tracing service; OpenTelemetry instruments FastAPI + SQLAlchemy + httpx.

---

## 7. Step 4A execution order

1. Dependency lock (requirements.txt, package.json)
2. Alembic + async engine scaffolding
3. 20 SQLAlchemy models
4. `0001_initial_schema.py` migration (extensions, hypertables, IVFFlat)
5. 12 async repositories returning Pydantic domain models
6. Auth services migrated from in-memory → repository-backed
7. `scripts/seed_dev_data.py`
8. `BrokerAdapter` ABC + `PaperBroker`
9. `OrderRouter` with full TopStep risk gate
10. `LiveModeController` with MFA + audit
11. 9 prompt spec modules
12. LLM router hardening + tool system
13. Market / Trader / PM nodes wired to real LLM
14. Unit + integration tests; 516-test baseline preserved
15. Runbook 11 + STEP4A_COMPLETE.md

---

## 8. What Step 4A explicitly defers to Step 4B

| Deferred item | Home |
|---|---|
| Tradovate adapter (REST + WS + JWT refresh) | `app/execution/tradovate/` |
| Rithmic adapter | `app/execution/rithmic/` |
| NinjaTrader bridge | `app/execution/ninjatrader/` |
| 6 remaining LLM nodes (Fundamentals, News, Sentiment, Bull, Bear, Risk × 3) | `app/services/agents/nodes/*` |
| Full 9 UI pages + shared components + WS channels | `app/ui/src/app/(dashboard)/*` |
| Kronos inference runtime | `app/services/ml/forecasting/` |
| FinRL DRL training + inference | `app/services/ml/agents/` |
| Ensemble meta-controller | `app/services/ml/ensemble/` |
| Caddy prod profile + secret rotation + backup/restore | `docker/`, `scripts/` |
| OTel/Sentry wiring + Jaeger | `app/services/observability/` |
| 48h soak / 500-user load / ZAP active / Playwright E2E | `tests/soak/`, `tests/load/`, `tests/e2e/playwright/` |

Every item above is scoped, pathed, and has acceptance criteria. None are stubs — they are scheduled work.
