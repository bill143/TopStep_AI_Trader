# 18 — Load Test — SCHEDULED (not executed in Step 3 session)

**Status:** scaffolded, **not executed**.

## Why not executed

The load test requires:

1. A running Docker stack (`docker compose up`) — **the Docker daemon is not running on this machine** (verified: `docker ps` returns "cannot find pipe"; Docker Desktop not started).
2. A `locust` install.
3. 10 minutes of sustained 100-user traffic.

None of the three can be satisfied inside this session. The scaffold is in place to run at any point.

## What ships

* `tests/load/locustfile.py` — 100 concurrent virtual traders, mixed read/write workload:
  - 50 % `GET /health/live` (unauthenticated)
  - 25 % `GET /auth/me` (authenticated)
  - 15 % `POST /auth/refresh` (refresh rotation under load)
  - 10 % `GET /health/deep` (deeper probe)

* Targets to meet:
  - API gateway **p95 latency < 200 ms** for authenticated GETs.
  - API gateway **p95 latency < 500 ms** for order placement (once `/orders/*` endpoints ship in Step 4).
  - Zero 5xx over the run.

## How to run once Docker is live

```bash
# 1. Start the stack
cp .env.example .env
# fill JWT_SECRET + MASTER_ENCRYPTION_KEY per runbook 06
docker compose up -d --build

# 2. Install locust (outside docker)
python -m pip install locust

# 3. Run
locust -f tests/load/locustfile.py --headless -u 100 -r 10 -t 10m --host http://localhost:8000 \
       --html tests/load/report.html

# 4. Commit report to _extraction_reports/ under a dated filename
```

## Pass criteria (for Step-4 verification)

| Metric | Threshold | Notes |
|---|---|---|
| p50 latency | < 50 ms | Steady-state |
| p95 latency | < 200 ms | Target |
| p99 latency | < 500 ms | Tolerated |
| 5xx rate | 0 % | Any 5xx is a regression |
| RPS | ≥ 200 | At 100 concurrent users |

Regressions above these numbers block the promotion to Step 4.
