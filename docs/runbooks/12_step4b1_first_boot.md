# Runbook 12 — Step 4B-1 first boot

Bringing a Step 4A-provisioned install up to Step 4B-1: running the new
migration, pointing the stack at the repository-backed auth store, and
verifying the 3 new UI pages (`/risk`, `/execution`, `/agents`) render live
data.

Prerequisites
--------------
- [ ] Runbook 11 (Step 4A first boot) complete: schema + seeds applied, admin user created.
- [ ] `.env` already contains `MASTER_ENCRYPTION_KEY`, `JWT_SECRET`, `POSTGRES_*`,
      `ANTHROPIC_API_KEY`.
- [ ] `TOPSTEP_AUTH_STORE=db` set (so the refactored router goes through the DB store).

## Step 1 — Rebuild + apply migration 0002

```bash
docker compose build api ui
docker compose up -d
docker compose exec api alembic upgrade head
```

Expected: one new migration `0002_broker_binding` applied. Verify:

```bash
docker compose exec postgres psql -U topstep -d topstep_ai_trader -c \
  "SELECT label, phase, broker_binding FROM accounts;"
```

Every row should show `broker_binding = paper`.

## Step 2 — Confirm auth-mode + health

```bash
docker compose logs api | grep auth_store
# expect: auth_store=db

curl -s http://localhost:8000/health/deep
# expect: {"status":"deep",...,"has_jwt_secret":true,"has_master_key":true}
```

All three new routers enforce authentication:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/risk/snapshot
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/execution/orders
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/agents/runs
# expect: 401 for each
```

## Step 3 — Log in + sanity-check the UI pages

1. Browse to `http://localhost:3000/login`, sign in with the admin credentials you set during the seed step.
2. After landing on `/dashboard`, click through the sidebar:
   - `/risk` — 3 TopStep gauges (TDD / MLL / Daily share), pre-trade simulator, kill-switch panel, compliance log.
   - `/execution` — mode badge, broker-binding selector, open positions, orders, fills, a note about the manual-order panel (Step 4B-2).
   - `/agents` — graph topology map, "Recent runs" tab (empty until the graph executes in paper mode), "Decision detail" tab, "Memory browser" (requires `OPENAI_API_KEY` for embeddings).

The pages are real production code; there are **no "COMING IN STEP 4" badges**
remaining on these three routes. The other 7 routes (`/register`, `/mfa`,
`/strategies`, `/backtest`, `/ml`, `/settings`, `/admin`) keep the Step-4A
scaffold and ship in Step 4B-2.

## Step 4 — Test a pre-trade simulation

On `/risk`, in the "Pre-trade simulator" card:
- Symbol: `MES`
- Direction: Long
- Contracts: 1
- Entry: 5000
- Stop ticks: 8

Click **Simulate**. Expected: a green `PASS` badge with a worst-case projected
equity ~$48,990 (50k starting – 8 ticks × $1.25 × 1 – commission ≈ $11).

## Step 5 — Flip broker binding (paper → paper, harmless test)

On `/execution`, under "Broker binding", set Target=`paper`, reason=`runbook
verification`, leave MFA empty. Click Apply → should succeed. A row is written
to `audit_events` with `action='broker_binding_changed'`.

Flipping to `tradovate` / `rithmic` / `ninjatrader_observe` requires:
- admin role (check `/auth/me` role field)
- MFA enrolled + valid 6-digit code
- non-empty reason

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `/api/risk/snapshot` 404 "no accounts for user" | Seed step didn't run or user has no accounts | `python scripts/seed_dev_data.py --yes` after setting ADMIN_PASSWORD env var |
| Login works but `/risk` shows "Failed to load" | Token expired mid-session | Refresh page; TanStack Query retries, the JWT refresh happens server-side |
| `/api/agents/memory/search` returns `available=false` | `OPENAI_API_KEY` not configured | Add `OPENAI_API_KEY=<key>` to `.env` + restart api; memory retrieval is a no-op otherwise |
| Alembic upgrade fails "enum broker_binding already exists" | 0002 ran partially | `docker compose exec postgres psql -U topstep -d topstep_ai_trader -c "DROP TYPE IF EXISTS broker_binding CASCADE;"` then re-run |

## What Step 4B-1 does NOT ship (scoped to 4B-2)

- Tradovate / Rithmic / NinjaTrader live adapters
- 7 more UI pages (`/register`, `/mfa`, `/strategies`, `/backtest`, `/ml`, `/settings`, `/admin`)
- Kronos runtime + FinRL training
- Caddy prod profile / secret rotation / backup / OTel-Sentry-Jaeger / notifications / voice
- Manual-order endpoint `POST /api/execution/manual` — pipeline is ready; HTTP wiring is next.
- Playwright E2E specs + 1h soak + 500-user load + ZAP active

See `_extraction_reports/STEP4B-1_COMPLETE.md` §"Step 4B-2 scope" for the
ordered hand-off list.
