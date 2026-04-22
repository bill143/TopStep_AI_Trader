# 06 — Full-stack startup

## TL;DR

```bash
# 1. copy env template
cp .env.example .env

# 2. generate + paste a real master key
python -c "import os, base64; print(base64.b64encode(os.urandom(32)).decode())"
# → paste into MASTER_ENCRYPTION_KEY=

# 3. generate + paste a real JWT secret (>= 64 chars)
python -c "import secrets; print(secrets.token_urlsafe(64))"
# → paste into JWT_SECRET=

# 4. start the stack
docker compose up --build
```

Wait until every healthcheck goes green:

```bash
docker compose ps
```

You should see four services **healthy**: `topstep-postgres`, `topstep-redis`, `topstep-api`, `topstep-ui`.

## Endpoints

| URL | Purpose |
|---|---|
| http://localhost:3000 | UI (redirects to `/dashboard`) |
| http://localhost:3000/login | login page |
| http://localhost:8000/health/live | liveness probe |
| http://localhost:8000/health/ready | readiness probe |
| http://localhost:8000/health/deep | deep health (env sanity) |
| http://localhost:8000/docs | OpenAPI docs (dev only) |

## First run (no existing user)

```bash
curl -X POST http://localhost:8000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"correct-horse-battery-staple","role":"trader"}'
```

Then `curl -X POST http://localhost:8000/auth/login ...` to receive a token pair.

## Shutdown

```bash
docker compose down            # stop
docker compose down --volumes  # stop + reset DB / redis state
```

## Without Docker

```bash
# Backend
python -m pip install -r requirements.txt
export JWT_SECRET=...                # >= 32 bytes
export MASTER_ENCRYPTION_KEY=...     # base64 32 bytes
uvicorn app.services.api_gateway.main:app --reload

# Frontend
cd app/ui
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

## Pre-requisites for a real stack

* PostgreSQL 16 with TimescaleDB + pgvector (Step-4 persistence migrations go live on first boot).
* Redis 7+ (Streams + LRU cache).
* Valid Anthropic API key (primary LLM) and/or OpenAI key (fallback) — only needed when real agent nodes are wired.
