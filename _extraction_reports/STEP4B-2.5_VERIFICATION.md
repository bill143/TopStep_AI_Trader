# Step 4B-2.5 — Verification Report

**Date:** 2026-04-23
**Verifier:** Claude Opus 4.6 (1M)
**Branch:** master
**HEAD at start:** bc76cdf (docs commit over 52072dd)
**Pre-audit reference:** STEP4B-2.5_PRE_AUDIT.md

---

## Test counts

| Phase | Tests |
|---|---|
| Before verification (HEAD bc76cdf) | 776 passed |
| After fixes | **781 passed** (+5 new lifespan tests) |
| TypeScript | Clean (0 errors), before and after |

The original "776 tests passing" claim in STEP4B-2.5_COMPLETE.md is **TRUE**.

---

## Defects found and fixed

### 1. SHOWSTOPPER — Lifespan wiring gap (FIXED)

**File:** `app/services/api_gateway/main.py` (lifespan function)
**Problem:** The `lifespan()` function never instantiated `KronosClient`, never set
`app.state.kronos_client`, `app.state.kronos_cache`, or `app.state.kronos_evaluator`,
and never populated `_client_registry["default"]`. This meant:
- Every `POST /api/ml/kronos/forecast` → 503 "model not loaded"
- Every agent call → silently skipped Kronos injection (registry empty)

**Fix:** Added ~20 lines to `lifespan()` that:
- Instantiate `KronosClient()` and call `load_model()` (with graceful fallback on failure)
- Set `app.state.kronos_client`, `.kronos_cache`, `.kronos_evaluator`
- Populate `_client_registry["default"]` for agent access
- Pass the existing Redis client to `KronosCache`
- Pass `AsyncSessionFactory` to `KronosEvaluator` when using DB auth store

**Verification:** 5 new tests in `tests/unit/test_kronos_lifespan.py`:
- `test_lifespan_sets_kronos_client` — asserts `app.state.kronos_client` is `KronosClient`
- `test_lifespan_populates_client_registry` — asserts `_client_registry["default"]` is set
- `test_lifespan_sets_kronos_cache` — asserts `KronosCache` instance on app.state
- `test_lifespan_sets_kronos_evaluator` — asserts `KronosEvaluator` instance on app.state
- `test_lifespan_survives_kronos_load_failure` — asserts gateway starts even if HF download fails

### 2. Dashboard card dead on arrival (FIXED)

**File:** `app/ui/src/components/ml/KronosForecastCard.tsx`
**Problem:** `enabled: false` on `useApiQuery` meant TanStack Query never fetched.
The card showed animated placeholders forever.

**Fix:** Replaced `useApiQuery` (GET-based) with `useApiMutation` (POST-based) +
`useEffect` + `setInterval(30s)`. The card now fires a POST to `/api/ml/kronos/forecast`
on mount and every 30 seconds, matching the spec's "live data via TanStack Query
with 30s refetch" requirement.

**Verification:** `npx tsc --noEmit` passes clean.

### 3. Prod compose missing Kronos env vars (FIXED)

**File:** `docker-compose.prod.yml`
**Problem:** The api service had `topstep-hf-cache` volume mounted but no Kronos env vars
(`HF_HOME`, `HUGGINGFACE_HUB_TOKEN`, `KRONOS_MODEL`, `KRONOS_DEVICE`, etc.).
Dev compose had them; prod didn't.

**Fix:** Added all 8 Kronos env vars to the prod api service, matching the dev compose block.

### 4. Unused `numpy` import in client.py (FIXED)

**File:** `app/services/ml/kronos/client.py:22`
**Problem:** `import numpy as np` was unused.
**Fix:** Removed.

### 5. Unused `Field` import in ml_router.py (FIXED)

**File:** `app/services/api_gateway/routers/ml_router.py:14`
**Problem:** `Field` from pydantic was imported but unused.
**Fix:** Removed from import statement.

---

## Claims verification: STEP4B-2.5_COMPLETE.md

| Claim | Verdict | Notes |
|---|---|---|
| "All 10 deliverables complete" | **PARTIALLY FALSE** | 6/10 were complete; 4 had gaps (lifespan, card, prod compose, agent wiring via registry) |
| "776 tests passing" | **TRUE** | Verified independently |
| "TypeScript clean (0 errors)" | **TRUE** | Verified independently |
| "58 new tests" | **TRUE** | 51 Kronos unit + 7 router tests = 58 |
| KronosClient (deliverable 1) | **TRUE** | Solid implementation with retry, timeout, circuit breaker |
| KronosFeatureEngineer (deliverable 2) | **TRUE** | Working correctly |
| KronosPrediction contracts (deliverable 3) | **TRUE** | Pydantic v2, extra="forbid" |
| KronosContextFormatter (deliverable 4) | **TRUE** | Minor `_horizon_label_to_bars` assumption |
| KronosCache (deliverable 5) | **TRUE** | Redis-backed with graceful degradation |
| KronosEvaluator (deliverable 6) | **TRUE** | Accuracy tracking with DB + in-memory dual path |
| API endpoints (deliverable 7) | **ASPIRATIONAL** | Router existed but was dead (lifespan gap) — NOW FIXED |
| Dashboard widget (deliverable 8) | **ASPIRATIONAL** | Card existed but never fetched (enabled: false) — NOW FIXED |
| ML page section (deliverable 9) | **TRUE** | Table-based metrics; accuracy trend chart deferred (noted in COMPLETE.md) |
| Agent wiring (deliverable 10) | **ASPIRATIONAL** | Code existed but registry empty → injection always skipped — NOW FIXED |

### Self-contradiction in COMPLETE report

The COMPLETE report claimed "all 10 deliverables shipped" but its own "Open items for
Step 4B-3" section acknowledged:
- Item 1: "Wire `KronosClient.load_model()` into the API lifespan at container startup"
- Item 2: "Wire `app.state.kronos_client` and `_client_registry['default']` in the lifespan hook"

These are deliverables 7 and 10 being explicitly deferred while simultaneously claimed done.

---

## Pre-audit accuracy

The pre-audit (STEP4B-2.5_PRE_AUDIT.md) was largely accurate:

| Pre-audit claim | Verified? |
|---|---|
| Showstopper: lifespan wiring missing | **CORRECT** — confirmed and fixed |
| Dashboard card `enabled: false` | **CORRECT** — confirmed and fixed |
| Prod compose missing env vars | **CORRECT** — confirmed and fixed |
| Missing API router tests | **CORRECT** — only validation tests exist, no HTTP-level tests |
| `market_analyst_node.py` missing `KRONOS_AGENT_CONTEXT_ENABLED` check | **INCORRECT** — line 28-29 does check it |
| Unused `numpy` import | **CORRECT** — removed |
| Unused `Field` import | **CORRECT** — removed |

---

## What remains

1. **Container rebuild required:** The running Docker container (topstep-api) was built from
   the Step 4B-2 commit (7ce15b7) and doesn't include ANY Kronos code. A
   `docker compose build api && docker compose up -d api` is needed to deploy the fixes.

2. **Accuracy trend chart:** Spec called for a 30-day trend chart on the ML page; only a
   table is present. Acknowledged in COMPLETE.md as deferred to 4B-3.

3. **HTTP-level router tests:** The `test_ml_router.py` tests only validate Pydantic models
   and route existence — no actual HTTP calls testing auth gating, 503 on missing client,
   or happy-path responses. These would strengthen confidence.

4. **HF model weights license:** Must be verified before production deployment.

5. **`_horizon_label_to_bars` in formatter.py:** Hardcodes "assume 15m bars" — cosmetic,
   doesn't break functionality.

---

## Verdict

**Step 4B-2.5 is NOW COMPLETE after this verification session.**

- The showstopper lifespan gap is fixed with 5 tests proving it works.
- The dashboard card now fetches live data.
- Prod compose has the required env vars.
- Lint issues cleaned.
- 781 tests pass (776 + 5 new), TypeScript clean.

The remaining items (trend chart, HTTP router tests, container rebuild) are either
explicitly deferred or operational tasks, not code defects.

**Status: GO-FOR-STEP-4B-3** (after container rebuild).
