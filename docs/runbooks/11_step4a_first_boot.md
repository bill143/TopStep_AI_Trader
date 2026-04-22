# Runbook 11 — Step 4A first boot

Bringing a fresh Step 4A install from zero to a working persistence layer
with the admin user, symbols, and account templates seeded.

Applies to: operator provisioning the dev or staging environment for the
first time after pulling the Step 4A branch.

---

## Prerequisites

- [ ] `docker compose ps` shows 4/4 healthy (postgres, redis, api, ui)
- [ ] `.env` contains `MASTER_ENCRYPTION_KEY`, `JWT_SECRET`, `POSTGRES_*`, `ANTHROPIC_API_KEY`
- [ ] Repo is at the `feat/step4-production-grade` branch (or equivalent working copy)

## Step 1 — Apply database migrations

Install the pinned backend deps inside the running api container (or, for
local dev, into the Python 3.11 venv):

```bash
docker compose exec api pip install -r /app/requirements.txt
```

Apply the Step 4A initial schema:

```bash
docker compose exec api alembic upgrade head
```

Expected: one migration (`0001_initial_schema`) applied. `timescaledb`,
`vector`, and `citext` extensions are created. Three hypertables
(`pnl_snapshots`, `market_data_bars`, `market_data_ticks`) are declared.
The IVFFlat cosine index on `agent_memory.embedding` is created.

Verify:

```bash
docker compose exec postgres psql -U topstep -d topstep_ai -c '\dt'
docker compose exec postgres psql -U topstep -d topstep_ai -c \
  "SELECT table_name FROM timescaledb_information.hypertables;"
```

Expect to see all 20 tables and 3 hypertables.

## Step 2 — Seed reference data

```bash
docker compose exec -e ADMIN_EMAIL=bill@oneillcontractors.com api \
  python scripts/seed_dev_data.py
```

When prompted, enter a password ≥ 12 characters. The script:

- Creates the admin user `bill@oneillcontractors.com` with role=admin
- Inserts 16 futures symbols (NQ/MNQ/ES/MES/RTY/M2K/YM/MYM/CL/MCL/NG/GC/MGC/SI/SIL/HG)
- Creates three account templates (Combine 50K / PA 50K / Funded 50K) owned by the admin
- Seeds 6 months of FOMC/NFP/CPI event dates as `news_scheduled` audit events

Re-run is safe — every insert checks for pre-existing rows.

## Step 3 — Switch the auth store to DB mode

The api service defaults to in-memory auth unless explicitly told otherwise.
Set `TOPSTEP_AUTH_STORE=db` in `.env` and restart the api service:

```bash
echo 'TOPSTEP_AUTH_STORE=db' >> .env
docker compose restart api
```

Verify the api log shows `auth_store=db` at startup (`docker compose logs api | grep auth_store`).

## Step 4 — Smoke test

```bash
# Health
curl -s http://localhost:8000/health/deep | jq .

# Login as admin
curl -s -X POST http://localhost:8000/auth/login \
  -H 'content-type: application/json' \
  -d '{"email":"bill@oneillcontractors.com","password":"<your-password>"}' | jq .
```

Expect a 200 with an access/refresh token pair. The user row lives in
PostgreSQL and the session in the `sessions` table.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `alembic upgrade head` fails with "extension not found: timescaledb" | Postgres image doesn't have Timescale | Ensure docker-compose is using `timescale/timescaledb-ha:pg16`, not stock `postgres:16` |
| `api` logs `auth_store=in_memory` after restart | `TOPSTEP_AUTH_STORE` not read | Confirm `.env` loaded by compose (`docker compose config \| grep TOPSTEP_AUTH_STORE`) |
| Login returns 401 | Wrong password *or* seed script was run before the schema existed | Re-seed after `alembic upgrade head`; admin row is safe to recreate if the password was forgotten |

## What Step 4A does NOT ship

Live broker adapters, full LLM-driven graph (6 of 9 nodes retain heuristics),
UI pages for the 9 routes, Kronos/FinRL, observability wiring, and the
extended test battery (48h soak / 500-user load / ZAP active / Playwright E2E)
are scoped to Step 4B. See `_extraction_reports/STEP4A_COMPLETE.md` for the
complete hand-off list.
