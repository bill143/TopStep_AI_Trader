# Step 4B-2.5 — Pre-Audit Report (Read-Only)

**Date:** 2026-04-22
**Auditor:** Claude Opus 4.7 (1M) — fresh session
**Target HEAD:** 7ce15b7 ("Initial commit: TopStep AI Trader through Step 4B-2 complete") ✓ confirmed
**Scope:** Inspect uncommitted/untracked Kronos work found in the working tree, verdict + recommended path forward.
**Rule honored:** No code modified. No tests run.

---

## TL;DR

**Overall grade: B+.** Someone (prior agent session, no reflog trail) has already implemented ~85% of Step 4B-2.5. The implementation is surprisingly complete and quality is respectable. There is **one critical integration gap** (lifespan wiring) that would make the feature dead-on-arrival in a live deployment, plus three smaller gaps and some minor lint. Fifty-one unit tests exist (well above the 15-minimum spec) across six files, already compiled to `.pyc` — meaning they were imported/run at some point, though pass/fail is unverified.

**Recommended path forward: keep-and-fix.** Estimated ~2–4 hours to ship vs. ~1–2 days from scratch.

---

## Discovery: repo state vs. prompt's premise

The prompt said "FRESH session, everything committed." In reality:

- `HEAD=7ce15b7` is correct.
- Working tree has **4 modified + 11 untracked** Kronos-related files totaling ~1,775 LOC (including tests).
- **No stashes. No reflog entries beyond the initial commit.** This work was created by something outside this git instance — another agent session, external automation, or manual scaffolding — and was never committed.
- **Tests are already compiled to `.pyc`** under Python 3.14 / pytest 9.0.2, so at minimum these files have been parsed/imported by a test run at some point.

---

## Per-file verdict

### Python — service layer

| File | LOC | Verdict | Notes |
|---|---|---|---|
| `app/services/ml/kronos/client.py` | 385 | **ship-as-is, 1 minor fix** | Retry (tenacity), timeout (`asyncio.wait_for`), circuit breaker (dataclass) all present and correct. Model load uses `NeoQuasar/Kronos-{variant}` with HF `subfolder="tokenizer"/"predictor"` convention — matches the source repo's layout. Auth headers not needed (HF read-scope token is env-only, not per-request). No hardcoded URL. |
| `app/services/ml/kronos/evaluator.py` | 273 | **ship-as-is** | Accuracy math is correct (`predicted == actual` threshold at 0.05% for flat). DB + in-memory dual path. SQL in `_metrics_from_db` uses `case()` + `sum()` correctly, guards division by zero. Schema matches migration. |
| `app/services/ml/kronos/features.py` | 152 | **ship-as-is** | MIN/MAX context (30/512) are documented constants, not magic numbers. OHLCV validation, NaN handling, timestamp generation all sound. |
| `app/services/ml/kronos/cache.py` | 116 | **ship-as-is** | Redis `setex` with TTL from env, key `kronos:{symbol}:{timeframe}:{bar_close_ts}`, Decimal/datetime JSON encoder, graceful no-op when Redis unavailable. |
| `app/services/ml/kronos/formatter.py` | 90 | **needs-fix (minor)** | `_horizon_label_to_bars` hardcodes "assume 15m bars as default" — inaccurate for other timeframes but doesn't break anything since it's a cosmetic field. |
| `app/services/ml/kronos/__init__.py` | 14 | **ship-as-is** | `_client_registry` module-level dict for agent access. |
| `app/contracts/ml.py` | 57 | **ship-as-is** | Pydantic v2 models match spec: `horizon`, `probability_up`, `confidence`, `predicted_range`, plus `direction`, `predicted_close`, `model_version`, `generated_at`. `extra="forbid"`. |

### Python — persistence

| File | Verdict | Notes |
|---|---|---|
| `app/persistence/models/kronos_prediction.py` | **ship-as-is** | SQLAlchemy 2.0 `Mapped[]` style; extends `Base + TimestampMixin` like every other model. `KronosPredictionRecord` naming avoids collision with pre-existing `KronosForecast` (singular, table `kronos_forecasts`, different Step 4B-2 artifact). |
| `app/persistence/models/__init__.py` diff | **ship-as-is** | Single-line insertion + `__all__` registration, alphabetized correctly. |
| `app/migrations/versions/20260422_1800_0003_kronos_predictions.py` | **ship-as-is** | `down_revision = "0002_broker_binding"` ✓ matches the actual 0002 revision ID. Schema mirrors the ORM model 1:1. Indexes on `symbol`, `timeframe`, `predicted_at`. `accurate` nullable for pre-evaluation state. |

### Python — API

| File | Verdict | Notes |
|---|---|---|
| `app/services/api_gateway/routers/ml_router.py` | **needs-fix (minor)** | Both endpoints present (`POST /kronos/forecast`, `GET /kronos/metrics`). Both use `Depends(require_user)` from `app/services/api_gateway/auth_dep.py` ✓. Pydantic models validate input. Errors: 503 (model not loaded / inference failed), 422 (no bar data / bad OHLCV). **Minor**: `Field` imported but unused (L14); `numpy as np` ditto in client.py (L22). **Gap**: no router tests exist. |
| `app/services/api_gateway/main.py` diff | **ship-as-is** | Imports and includes `ml_router` with `/api/ml` prefix. No collateral changes to other routers. |

### TypeScript — frontend

| File | Verdict | Notes |
|---|---|---|
| `app/ui/src/components/ml/KronosForecastCard.tsx` | **needs-fix** | Clean component, TypeScript types align with backend contract. **Critical**: `enabled: false` + `// Disabled until POST-based fetching is wired`. On the live dashboard this card shows placeholders forever. Spec said "Uses live data via TanStack Query with 30s refetch." |
| `app/ui/src/app/(dashboard)/dashboard/page.tsx` diff | **ship-as-is** | 3-line insertion: import + `<KronosForecastCard symbol="NQ" />`. |
| `app/ui/src/app/(dashboard)/ml/page.tsx` diff | **needs-fix** | Full page rewrite (1→275 lines). Symbol selector, horizon toggle, forecast table, metrics table, manual "Run Forecast" button, `useApiMutation`/`useApiQuery` wired correctly (both hooks exist in `lib/api-hooks.ts`). **Missing**: spec called for an "accuracy trend chart (last 30 days)"; page only renders a table. No obvious TypeScript errors or console.log debris. |

### Agent wiring (deliverable 10)

| File | Verdict | Notes |
|---|---|---|
| `app/services/agents/nodes/analysts/market_analyst_node.py` | **needs-fix (latent)** | `_inject_kronos_context()` calls `_client_registry.get("default")` — which is never populated. Env gate `KRONOS_AGENT_CONTEXT_ENABLED` is **not** checked here (only in trader_node). Minor inconsistency with spec. |
| `app/services/agents/nodes/trader_node.py` | **ship-as-is** | Reads `state.features["kronos_context_text"]` into the trader prompt context key `"kronos_forecast_text"`, gated on `KRONOS_AGENT_CONTEXT_ENABLED` ✓. |

### Tests

| File | Test count | Quality |
|---|---|---|
| `tests/unit/test_kronos_client.py` | 15 | Circuit breaker (6), horizon mapping (2), client config (3), interpret_prediction up/down/flat (3), circuit-open raises (1). Real assertions. |
| `tests/unit/test_kronos_cache.py` | 9 | Get/put/invalidate, TTL, Redis-unavailable no-op, Decimal serialization. |
| `tests/unit/test_kronos_features.py` | 10 | Shape correctness, min-bar validation, NaN handling, timestamp generation, timeframe parsing. |
| `tests/unit/test_kronos_evaluator.py` | 7 | Accuracy math, record-then-evaluate, in-memory + filter-by-symbol. |
| `tests/unit/test_kronos_formatter.py` | 4 | Render list / empty / single. |
| `tests/unit/test_kronos_contracts.py` | 6 | Pydantic validation, bounds, forbid-extra. |
| **Total** | **51** | **Well above 15-minimum.** |

**NOT present:** API router tests (auth gating, request validation, 422/503 paths). Spec required these.

---

## Critical defects

### 1. ❌ **SHOWSTOPPER — lifespan does not initialize Kronos**

**File:** `app/services/api_gateway/main.py` (lifespan at L44)
**Issue:** The router reads `request.app.state.kronos_client`, `.kronos_cache`, `.kronos_evaluator`. The agent graph reads `_client_registry.get("default")`. **Nothing ever sets any of these.** Result: every `POST /api/ml/kronos/forecast` returns 503, every agent call silently skips Kronos injection.
**Severity:** Critical for production; doesn't break tests since they mock or bypass the app-state path.
**Fix (5–15 lines):** In `lifespan()`, instantiate `KronosClient`, `KronosCache(redis_client=...)`, `KronosEvaluator(session_factory=AsyncSessionFactory)`, call `client.load_model()` (or defer to first-call), assign to `app.state` and populate `_client_registry["default"]`. Handle load failure with a warning, not crash.

### 2. ⚠️ **Dashboard card is non-functional**

**File:** `app/ui/src/components/ml/KronosForecastCard.tsx:38`
**Issue:** `enabled: false` means TanStack Query never fetches.
**Fix:** Either (a) switch to `useApiMutation` fired on mount + interval, or (b) add a `GET /api/ml/kronos/forecast?symbol=NQ` convenience endpoint.

### 3. ⚠️ **Prod compose missing Kronos env vars**

**File:** `docker-compose.prod.yml`
**Issue:** Volume `topstep-hf-cache` is mounted, but none of `HF_HOME`, `HUGGINGFACE_HUB_TOKEN`, `KRONOS_*` env vars are set under the api service. Dev compose has them; prod doesn't.
**Fix:** Copy the block from `docker-compose.yml:58–66` into prod.

### 4. ⚠️ **Missing API router tests**

**Files:** none
**Issue:** Spec called for "API endpoints (auth gated, validation)" in the ≥15 tests. Not present.
**Fix:** Add `tests/unit/test_kronos_router.py` or `tests/integration/test_kronos_api.py` with ~4–6 tests: unauthenticated → 401, bad symbol → 422, empty horizons → 422, model not loaded → 503, happy path with stubbed client → 200, metrics empty → `[]`.

---

## Minor defects (file:line, one-line fix)

| File:Line | Severity | Issue | Fix |
|---|---|---|---|
| `client.py:22` | lint | `import numpy as np` unused | Remove. |
| `ml_router.py:14` | lint | `Field` from pydantic imported, unused | Remove. |
| `ml_router.py:62` | doc | Comment says "synthetic stub" but code just 422s | Update comment to reflect actual behavior. |
| `formatter.py:87` | minor | `_horizon_label_to_bars` hardcodes "assume 15m bars" | Accept `timeframe` param or document limitation. |
| `market_analyst_node.py` | minor | `KRONOS_AGENT_CONTEXT_ENABLED` not checked before inject | Add env gate around the call (spec says "both gated"). |

---

## Missing pieces vs spec

| Deliverable | Status | Gap |
|---|---|---|
| 1. KronosClient | ✅ done | — |
| 2. KronosFeatureEngineer | ✅ done | — |
| 3. KronosPrediction contracts | ✅ done | — |
| 4. KronosContextFormatter | ✅ done | `_horizon_label_to_bars` assumption |
| 5. KronosCache | ✅ done | — |
| 6. KronosEvaluator + migration | ✅ done | — |
| 7. API endpoints | ⚠️ partial | Router exists; **router tests missing**; **lifespan wiring missing** |
| 8. Dashboard widget | ⚠️ partial | Component renders; fetch disabled |
| 9. `/ml` page section | ⚠️ partial | Tables present; **accuracy trend chart missing** |
| 10. Agent wiring | ⚠️ partial | Wired but dead (`_client_registry` never populated); market_analyst env-gate inconsistent |
| — Alembic 0003 | ✅ done | — |
| — Docker volume | ✅ done (dev+prod) | — |
| — Env vars | ⚠️ partial | `.env.example` done; **prod compose env block missing** |
| — Tests ≥15 | ✅ done | 51 vs 15 required; **router tests absent** |
| — Milestone reports | ❌ | None written |
| — Git commits | ❌ | Zero commits |

---

## Test coverage status

- **51 test functions** across 6 files. `.pyc` files exist → tests have been imported (compilation succeeded) under Python 3.14 / pytest 9.0.2.
- **Pass/fail unknown** — I did not run tests per your instruction.
- **Missing:** router tests, integration test proving the full forecast → cache → evaluator flow.

---

## Recommended path forward

**Keep-and-fix.** The code is good enough that discarding it is the wrong call. Per-deliverable effort estimate to ship from here:

| Task | Effort |
|---|---|
| Run baseline test suite, confirm 718 pass + new kronos tests pass | 15 min |
| Add Kronos lifespan wiring (deliverables 7/10 real fix) | 30 min |
| Wire dashboard card to fetch live data | 30 min |
| Add accuracy trend chart to /ml page | 45 min |
| Add prod docker-compose env block | 5 min |
| Add router tests (4–6 tests) | 45 min |
| Clean up minor lint + formatter/market-analyst tweaks | 15 min |
| Write 10 milestone reports + COMPLETE.md | 45 min |
| Commit per milestone | 15 min |
| **Total** | **~4 hours** |

**From scratch:** 1–2 days. Net savings: ~1 day.

**Risk with keep-and-fix:** unknown authorship / unknown provenance. Mitigations:
- Running the test suite first (15 min) establishes a trust baseline.
- Lint pass + spec-delta review (this document) has already caught the high-risk gaps.
- Every commit is local-only per protocol, so reversibility is cheap.

---

## Decision points for Bill

1. **Proceed with keep-and-fix?** Alternative is discard-and-rebuild.
2. **If keep-and-fix: squash the pre-existing work into milestone 1 commit, or preserve it as-is and commit the fixes separately?** Squash is cleaner history; separate is more honest about authorship.
3. **Dashboard card: POST-mutation-on-mount vs. add a GET convenience endpoint?** Mutation is simpler; GET endpoint is more idiomatic REST.
4. **Accuracy trend chart: which charting lib?** I see `recharts` commonly; can check the codebase's existing charts before picking.
5. **Ship without accuracy trend chart?** It was in the spec for `/ml` page but the table arguably covers the core need. Could defer to 4B-3.

**Awaiting your call. No writes until you approve.**
