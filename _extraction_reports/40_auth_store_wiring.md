# 40 — Auth store wiring fix

**Date:** 2026-04-22
**Scope:** Login-time 401s that cascaded into every authenticated page (`/risk`, `/execution`, `/agents`) appearing broken.
**Fix class:** Configuration / silent-fallback hazard. No code logic changes to auth or routing.

---

## Reported symptom

- `/login` returned `401 Unauthorized` for the seeded admin user (`bill@oneillcontractors.com`) with the correct password.
- Every `/api/risk/*`, `/api/execution/*`, `/api/agents/*` request returned 401 in Chrome DevTools.
- `/dashboard` appeared to work (HTTP 200), which made the failure look like a UI-specific fetcher problem on the new pages.

## Original (incorrect) diagnosis

The bug report hypothesised that TanStack Query fetchers on the three new pages were not attaching `Authorization: Bearer <access_token>`, while `/dashboard`'s fetchers did. Proposed fix: create a shared auth-aware `apiFetch` client and refactor the three pages onto it.

**This diagnosis was wrong:**

1. All three "broken" pages already used the auth-aware `useApiQuery` / `useApiMutation` hooks from `app/ui/src/lib/api-hooks.ts`, which reads `accessToken` from the Zustand auth store and passes it through to `apiFetch` as a Bearer header. There are zero raw `fetch()` calls in `risk/page.tsx`, `execution/page.tsx`, or `agents/page.tsx`.
2. `/dashboard` "worked" because `dashboard/page.tsx` made zero API calls — it rendered a hardcoded `sample` object. The comment in the file explicitly said `// Server-rendered sample snapshot. Replace with TanStack Query hook once API wired.` The 200 response on `/dashboard?` was the Next.js page shell, not an authenticated API call.
3. Login itself was returning 401, which meant no token was ever being minted — so downstream 401s were a consequence of login failure, not a different bug.

## Root cause

**File:** `app/services/api_gateway/main.py`, lifespan startup (lines 57–69).

```python
mode = os.environ.get("TOPSTEP_AUTH_STORE", "").strip().lower()
if not mode:
    mode = "db" if settings.api_gateway.environment is Environment.PRODUCTION else "memory"

if mode == "db":
    app.state.user_store = DbUserStore(AsyncSessionFactory)
else:
    app.state.user_store = InMemoryUserStore()
```

The `api` container was starting with `ENVIRONMENT=development` (default in `docker-compose.yml:43` — `ENVIRONMENT: ${ENVIRONMENT:-development}`) and no explicit `TOPSTEP_AUTH_STORE` override. The lifespan therefore bound `InMemoryUserStore()` as `app.state.user_store`.

`auth_router.py:139` consequently saw an **empty user store** on every login attempt:

```python
user = await store.get_by_email(creds.email)
if user is None or not pw.verify(...):
    raise HTTPException(status_code=401, detail="invalid credentials")
```

`user is None` → 401. Every login, every credential combination.

The seeded admin user, 16 symbols, 3 accounts, and 19 news events all sat in Postgres, completely invisible to the auth router.

## Fix applied

Two small, reversible config edits — no application code touched.

### 1. `.env` — added explicit selector

```diff
 # ── JWT ───────────────────────────────────────────────────────────
 JWT_ALGORITHM=HS256
 JWT_ACCESS_EXPIRY_MINUTES=30
 JWT_REFRESH_EXPIRY_DAYS=7

+# ── Auth store ────────────────────────────────────────────────────
+# "db" = DbUserStore (reads seeded users from Postgres)
+# "memory" = InMemoryUserStore (hermetic, for tests / uvicorn without DB)
+TOPSTEP_AUTH_STORE=db
+
 # ── CORS ──────────────────────────────────────────────────────────
```

### 2. `docker-compose.yml` — forward the variable into the api container

```diff
     environment:
       ENVIRONMENT: ${ENVIRONMENT:-development}
       API_HOST: 0.0.0.0
       API_PORT: 8000
       CORS_ALLOW_ORIGINS: ${CORS_ALLOW_ORIGINS:-http://localhost:3000}
       JWT_SECRET: ${JWT_SECRET}
       MASTER_ENCRYPTION_KEY: ${MASTER_ENCRYPTION_KEY}
       DATABASE_URL: postgresql+asyncpg://${POSTGRES_USER:-topstep}:${POSTGRES_PASSWORD:-topstep_dev_password}@postgres:5432/${POSTGRES_DB:-topstep_ai}
       REDIS_URL: redis://redis:6379/0
       LOG_LEVEL: ${LOG_LEVEL:-INFO}
+      TOPSTEP_AUTH_STORE: ${TOPSTEP_AUTH_STORE:-db}
       ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY:-}
       OPENAI_API_KEY: ${OPENAI_API_KEY:-}
```

The compose-side default (`:-db`) means the correct behaviour holds even if `.env` is lost or regenerated — `memory` now requires an explicit opt-in.

Applied with `docker compose up -d --force-recreate api`. Inside the recreated container, `printenv TOPSTEP_AUTH_STORE` returns `db`.

## Verification

`POST http://localhost:8000/auth/login` with the seeded admin credentials:

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIyYWQ5YzQ4Mi0xZTYwLTQ4NDUtOWEwOS1hNTE4NmVjOWJjNmEiLCJyb2xlIjoiYWRtaW4i...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in_seconds": 900
}
```

Decoded access-token claims: `sub=2ad9c482-1e60-4845-9a09-a5186ec9bc6a`, `role=admin`, `iss=topstep-ai-trader`. Confirms the `DbUserStore` is reading the Postgres-seeded admin row.

## Risk: this fix is a trip-wire, not a guarantee

**The fallback behaviour is still in the code.** If `TOPSTEP_AUTH_STORE` is unset *and* `ENVIRONMENT` is not `"production"`, the gateway silently runs against an empty in-memory store. A reader sees "healthy" health checks, "200" responses from `/health/*`, and 609 passing tests (tests use the in-memory store by design) — nothing signals that the store is empty until a user tries to log in.

The failure mode also **looks like a UI bug** from the front end, as this incident demonstrated: a front-end engineer pulled into debugging will spend hours inspecting fetchers, headers, and TanStack Query config before the culprit — a backend store-selection default — is found.

### Recommendation (ordered by preference)

1. **Fail closed at startup.** Remove the `"memory"` default. If no `TOPSTEP_AUTH_STORE` is set, raise:
   ```python
   raise RuntimeError(
       "TOPSTEP_AUTH_STORE must be 'db' or 'memory'. "
       "Set it explicitly in .env or docker-compose.yml — no safe default."
   )
   ```
   Tests that need the in-memory store set the env var explicitly (most already do via fixtures). Dev/prod containers must set it in their env files. Silent fallback is eliminated.

2. **Or: default to `"db"` for all environments.** The dev stack already has Postgres; there's no reason the in-memory store should be the default. Change the lifespan to:
   ```python
   mode = os.environ.get("TOPSTEP_AUTH_STORE", "db").strip().lower()
   ```
   Tests still work by overriding `TOPSTEP_AUTH_STORE=memory` in their fixtures.

3. **Add a startup assertion.** If `mode == "db"`, verify at least one user exists (or admin exists) and log a loud warning if not. Catches the empty-DB case alongside the misconfiguration case.

Option 1 is strongest. Option 2 is the minimum viable change if 1 is too disruptive for the test harness.

## What was actually landed

Recommendation #1 ("fail closed at startup") was implemented in this same session, immediately after the config-level fix above. The silent-fallback branch no longer exists.

### Code change — `app/services/api_gateway/main.py` lifespan

The selector was rewritten to require an explicit value:

```python
mode = os.environ.get("TOPSTEP_AUTH_STORE", "").strip().lower()
if mode not in ("db", "memory"):
    raise RuntimeError(
        "TOPSTEP_AUTH_STORE must be set to 'db' or 'memory' "
        "(got %r). Configure it in .env, docker-compose.yml, or the test "
        "fixture — there is no safe default." % (mode or "<unset>")
    )
```

No `Environment.PRODUCTION` branch, no `"db" if prod else "memory"` default. Unset or unrecognised values raise on the first startup line, well before any request is served.

### Compose change — `docker-compose.yml`

The `${TOPSTEP_AUTH_STORE:-db}` default is retained (so `docker compose up` continues to work out of the box) but is now documented as a dev convenience layered on top of the code contract:

```yaml
# Required by the gateway lifespan — unset/invalid values raise
# RuntimeError at startup. The ":-db" default here is a convenience for
# dev containers; the code enforces explicit "db" or "memory".
TOPSTEP_AUTH_STORE: ${TOPSTEP_AUTH_STORE:-db}
```

### Test coverage — `tests/test_lifespan_wiring.py` (new file)

Four cases, all passing on host Python 3.14.3 with the current repo:

```
tests/test_lifespan_wiring.py::test_db_mode_binds_db_user_store              PASSED
tests/test_lifespan_wiring.py::test_memory_mode_binds_in_memory_user_store   PASSED
tests/test_lifespan_wiring.py::test_unset_raises_runtime_error               PASSED
tests/test_lifespan_wiring.py::test_invalid_value_raises_runtime_error       PASSED
```

The `db` case stubs `app.persistence.session._ensure_bound` so it remains hermetic (no Postgres required for a unit test that only exercises the selector). The `unset` and `invalid` cases expect `RuntimeError` with message matching `/TOPSTEP_AUTH_STORE/`.

### Pre-existing test updated — `tests/integration/test_auth_flow.py`

The `_env()` helper previously didn't set `TOPSTEP_AUTH_STORE`, so under the old code it silently picked `"memory"`. Under fail-closed it would raise at `TestClient(app).__enter__`. Added `os.environ["TOPSTEP_AUTH_STORE"] = "memory"` to the helper. All 9 cases in that file still pass; no logic change.

### Verification after rebuild

1. `docker compose build api && docker compose up -d --force-recreate api` — container came up healthy in ~12s.
2. `POST /auth/login` with seeded admin returned a valid JWT (`access_token` with `role=admin`, `expires_in_seconds: 900`). Confirms the `db` branch is still wired and the seeded admin is still reachable.
3. Ran `pytest -p no:postgresql tests/test_lifespan_wiring.py tests/integration/test_auth_flow.py -v` against the host Python — 13 passed, 0 failed.

Note on test runner: `pytest_postgresql` autoloads as a plugin and tries to import `psycopg` native bindings. The api container image ships without `libpq`, so tests must be run either on the host or with `-p no:postgresql` to disable that plugin. This is a pre-existing setup constraint, not something introduced by this change.

## Residual (deferred to Step 4B-2 or later)

- **End-to-end auth smoke test** against the real docker stack (`tests/e2e/`). Would assert `POST /auth/login` with the seeded admin returns a JWT when the stack is `docker compose up`. A CI-level version of the manual verification above — would have caught the original bug before it landed.
- **Refresh-token-in-httpOnly-cookie** backend change (see "Design debt surfaced during the refresh/retry work" below). Closes the one remaining place UI code handles a long-lived credential directly.

## Follow-ups bundled with this fix (front-end)

Two UI items shipped in the same sitting because they were blocked by (or adjacent to) the login-working-at-all premise:

1. **`/dashboard` wired to live endpoints.** Replaced the hardcoded `sample` object with `useApiQuery<RiskSnapshot>(['risk', 'snapshot'], '/api/risk/snapshot', { refetchInterval: 5_000 })`. Shares the query key with `/risk` so TanStack Query dedupes. `AgentFeed` receives `thoughts={[]}` with an inline deferral note — no `/api/agents/*` endpoint currently returns structured per-graph-node thoughts.
2. **401 → refresh → retry in `lib/api.ts`.** On any non-`/auth/*` request returning 401, `apiFetch` calls `POST /auth/refresh` with the stored refresh token, updates the store via a new `setTokens` method, and retries once. Refresh failure or a second 401 clears the session and redirects to `/login`. Concurrent 401s coalesce into one refresh call via a module-level in-flight promise.

### Design debt surfaced during the refresh/retry work

The auth store's original comment read:
> *Refresh token lives in httpOnly cookie (set by backend) and is NEVER persisted here.*

In reality the backend returns the refresh token in the `/auth/login` JSON body and sets no cookie. The UI login flow previously **discarded** it entirely — which meant the refresh/retry feature could not have worked even if the fetcher code was in place. The short-term fix stores the refresh token in Zustand (localStorage-persisted) alongside the access token. The long-term fix is a backend change:

```python
# In /auth/login response handler — pseudocode
response.set_cookie(
    key="topstep_refresh",
    value=pair.refresh_token,
    httponly=True,
    secure=True,          # prod only; dev can relax with env-gated flag
    samesite="strict",
    max_age=refresh_ttl_seconds,
    path="/auth/refresh",  # scope the cookie to the one endpoint that reads it
)
# And drop refresh_token from the JSON body once the UI reads from cookie.
```

Paired with a UI change that reads refresh from `document.cookie` (impossible for httpOnly — the point is the UI *doesn't* touch it; it just calls `/auth/refresh` which reads the cookie server-side, with `credentials: 'include'` on fetch, which the client already sets). This is a separate, scopeable piece of work — not done here.

## Summary table

| Layer | Finding | Action |
|---|---|---|
| Gateway lifespan | Silent fallback to `InMemoryUserStore` when env unset + non-prod | `.env` + compose now set `TOPSTEP_AUTH_STORE=db` |
| Original UI diagnosis | Premise wrong — 3 pages already authed; `/dashboard` wasn't a control case | Archived — no `api-client.ts` created |
| `/dashboard` page | Still on hardcoded sample data | Wired to `/api/risk/snapshot` via shared query key |
| `lib/api.ts` | No 401→refresh→retry path | Added, with concurrent-call coalescing |
| Auth store | Claimed refresh-in-cookie, actually discarded refresh token entirely | Now persists refresh token; backend cookie change filed as follow-up |
| Lifespan safety | `mode == "memory"` is an undiscoverable failure mode | Recommendation: fail closed at startup (option 1) or default to `"db"` (option 2) |

**Files changed:**
- `.env` — added `TOPSTEP_AUTH_STORE=db`
- `docker-compose.yml` — forward `TOPSTEP_AUTH_STORE` into the `api` service env with a `:-db` dev default; comment documents that the code enforces the contract
- `app/services/api_gateway/main.py` — lifespan rewritten to fail closed on unset/invalid `TOPSTEP_AUTH_STORE`
- `tests/test_lifespan_wiring.py` — new file, 4 cases pinning the fail-closed contract
- `tests/integration/test_auth_flow.py` — `_env()` helper now sets `TOPSTEP_AUTH_STORE=memory` explicitly
- `app/ui/src/lib/api.ts` — refresh/retry logic
- `app/ui/src/stores/auth-store.ts` — `refreshToken` field + `setTokens` method
- `app/ui/src/app/(auth)/login/page.tsx` — persist refresh token from login response
- `app/ui/src/app/(dashboard)/dashboard/page.tsx` — live `/api/risk/snapshot` wiring

**Container operations:**
- `docker compose up -d --force-recreate api` (first pass — env change)
- `docker compose build api && docker compose up -d --force-recreate api` (second pass — lifespan code change)
- `docker compose build ui && docker compose up -d ui` (UI code changes)
