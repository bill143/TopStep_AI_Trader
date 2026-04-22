# TopStep AI Trader

Institutional-grade autonomous futures trading platform. Built to pass the
TopStep combine, keep the funded account, and generate risk-adjusted alpha
within those constraints.

> **Status (Step 3 complete):** STAGING-READY. Backend auth + vault + API
> gateway production-quality; frontend scaffold + dashboard live;
> deployment config + CI + OWASP mapping shipped. **516 / 516 tests pass.**
> Live broker adapters, full UI, and stack-up verification land in Step 4.

---

## Architecture

```
                ┌──────────────────────────────────────────┐
                │   Next.js 14 UI (app/ui/)                │
                │   dark-locked institutional design       │
                └─────────────────┬────────────────────────┘
                                  │  HTTPS + JWT
                                  ▼
  ┌───────────────────────────────────────────────────────────┐
  │  FastAPI API Gateway (app/services/api_gateway/)          │
  │  CORS · CSP · HSTS · X-Request-ID · structured logging    │
  │  /health/live /health/ready /health/deep   /auth/*        │
  └─────┬────────┬────────┬────────┬────────┬─────────────────┘
        │        │        │        │        │
        ▼        ▼        ▼        ▼        ▼
    ┌───────┐ ┌───────┐ ┌──────┐ ┌──────┐ ┌────────┐
    │ auth  │ │ risk  │ │ exec │ │ data │ │ agents │
    │ JWT   │ │ TDD · │ │paper │ │ bars │ │Graph + │
    │ MFA   │ │ MLL · │ │Trado │ │cache │ │LLM fus.│
    │ vault │ │Consis │ │Rithm │ │      │ │(Apache-│
    │ RBAC  │ │Kill   │ │(S4)  │ │      │ │2.0 src)│
    └───────┘ └───────┘ └──────┘ └──────┘ └────────┘
            │                    │
            ▼                    ▼
    ┌─────────────────────────────────────────┐
    │ PostgreSQL 16 + TimescaleDB + pgvector  │   (Step 4)
    │ Redis Streams (bus + cache)             │
    └─────────────────────────────────────────┘

    Observability: structlog · OpenTelemetry · Sentry · JSONL audit
```

Full blueprint: `docs/architecture/ELITE_BLUEPRINT.md`.

---

## Quickstart

### Option A — Docker (recommended)

```bash
cp .env.example .env

# Generate real crypto material:
python -c "import secrets; print(secrets.token_urlsafe(64))"                    # → JWT_SECRET
python -c "import os, base64; print(base64.b64encode(os.urandom(32)).decode())" # → MASTER_ENCRYPTION_KEY

# Paste both into .env, then:
docker compose up --build
```

UI: http://localhost:3000 · API: http://localhost:8000 · Docs: http://localhost:8000/docs

Full runbook: `docs/runbooks/06_full_stack_startup.md`.

### Option B — Backend only (dev)

```bash
python -m pip install -r requirements.txt
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(64))')"
export MASTER_ENCRYPTION_KEY="$(python -c 'import os, base64; print(base64.b64encode(os.urandom(32)).decode())')"
uvicorn app.services.api_gateway.main:app --reload
```

### Run the test suite

```bash
python -m pytest tests/ -q
# → 516 passed
```

### Run the end-to-end backtest

```bash
python -m pytest tests/e2e/test_backtest_end_to_end.py -v -s
# → 1 passed; prints a deterministic NQ backtest summary with TopStep compliance held
```

---

## TopStep compliance (SUPREME)

Every order path — UI manual, strategy, agent, ML ensemble — crosses the
same gate: `PreTradeSimulator.check(intent)` composes the Step-1 rules
(TDD ledger, lifetime MLL, consistency) into a single verdict. **No order
is submitted without this check.**

- Kill-switch (MFA-gated reset): `risk/kill_switch/unified_kill_switch.py`
- TDD ledger (SQLite-persisted): `risk/topstep_rules/trailing_drawdown_ledger.py`
- MLL guard (latching): `risk/topstep_rules/lifetime_mll.py`
- Consistency rule (≤ 50 % single-day): `risk/topstep_rules/consistency_rule.py`
- Pre-trade simulator: `app/core/pre_trade_simulator.py`
- Audit log (append-only JSONL): `compliance/topstep_audit_log.py`

All five at **100 % branch coverage** in unit tests.

---

## License posture

No GPL or proprietary source is copied into this workspace:

| Upstream source | License | Posture |
|---|---|---|
| TopStepTrader (Step 1) | proprietary | not copied |
| FinRL · jesse · Kronos (Step 2) | MIT | clean-room ports with attribution |
| backtrader · freqtrade (Step 2) | GPL-3 | not copied; runtime deps only (not installed by default) |
| enescingoz/TradingAgents (Step 3) | Apache-2.0 | clean-room re-shape with attribution headers |

Full audit: `_extraction_reports/STEP3_COMPLETE.md` §License audit.

---

## Layout

```
app/
├── core/                 engine, event bus, strategy base, pre-trade sim (Step 2)
├── settings/             env-driven Pydantic settings (Step 3)
├── contracts/            Pydantic models for inter-service payloads (Step 3)
├── services/
│   ├── api_gateway/      FastAPI app + middleware + routers (Step 3)
│   ├── auth/             JWT + MFA + bcrypt + AES-256-GCM vault + RBAC (Step 3)
│   ├── agents/           multi-agent graph (enescingoz fusion, Apache-2.0) (Step 3)
│   ├── strategy/         wraps Step-2 engine (Step 4 routes)
│   ├── risk/             wraps Step-1 rules (Step 4 routes)
│   ├── execution/        paper sim (Step 2); Tradovate/Rithmic (Step 4)
│   ├── data/             OHLCV + external connectors (Step 4 feeds)
│   └── ml/               inference + training orchestration (Step 4)
└── ui/                   Next.js 14 App Router, dark-locked (Step 3)
risk/                     topstep_rules · kill_switch · sizers · personas (Steps 1+2)
execution/                order primitives · paper broker · topstepx JWT (Steps 1+2)
data/                     instruments · feeds · caches · fixtures (Steps 1+2)
compliance/               append-only audit JSONL (Step 2)
config/                   accounts · symbols · schedules · topstep_compliance.yaml
docker/                   Dockerfiles · Caddyfile
docs/                     architecture · runbooks · UI catalog · API openapi
tests/                    unit · integration · e2e · load
```

---

## Documentation

- `docs/architecture/ELITE_BLUEPRINT.md` — full system blueprint
- `docs/architecture/SYSTEM_ARCHITECTURE.md` — layered architecture
- `docs/architecture/OWASP_COMPLIANCE.md` — Top-10 mapping
- `docs/architecture/DATA_MODEL.md` — Mermaid ERD for Step 4 persistence
- `docs/ui/COMPONENT_CATALOG.md` — UI component reference + design tokens
- `docs/api/openapi.json` — live FastAPI schema dump
- `docs/runbooks/00-09` — 10 operational runbooks

---

## Internal project, Bill Asmar. Not for public distribution.
