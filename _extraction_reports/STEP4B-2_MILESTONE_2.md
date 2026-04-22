# Step 4B-2 Milestone 2: POST /api/execution/manual

**Status:** COMPLETE  
**Date:** 2026-04-22  
**Tests:** 21 new (665 total passing, 0 regressions)

## What Shipped

### Backend

1. **`OrderPipeline.submit_manual()`** — new method in `app/services/execution/order_pipeline.py`.
   Skips ensemble fusion (human = decision-maker), runs constitutional review + TopStep risk gate + broker.
   Constructs a synthetic `EnsembleDecision` with confidence_100=100, tier="normal", source="manual".

2. **`POST /api/execution/manual`** — new endpoint in `app/services/api_gateway/routers/execution_router.py`.
   - Paper mode: `trader` or `admin` role required.
   - Live mode: `admin` + MFA required.
   - Validates: symbol, direction, contracts (>0), entry_price (>0), stop_ticks, take_profit_ticks, mfa_code format, reason length.
   - Delegates to `app.state.manual_order_handler` (injectable for testing).
   - Full audit log entry for every call.
   - Returns `ManualOrderResponse` with: status, placed, vetoes, ensemble_decision, constitutional_verdict, routing_result.

### Response models

| Model | Fields |
|-------|--------|
| `ManualOrderRequest` | symbol, direction, contracts, entry_price, stop_ticks, take_profit_ticks, mfa_code, reason |
| `ManualOrderResponse` | status, placed, vetoes, ensemble_decision, constitutional_verdict, routing_result |
| `EnsembleDecisionResponse` | direction, confidence_100, tier, size_contracts, rationale |
| `ConstitutionalVerdictResponse` | approved, violations, notes |
| `RoutingResultResponse` | status, vetoes, order_id, broker_order_id |

### Tests (21 new)

- **Pipeline unit tests (4):** manual happy path, constitutional block, direction preservation, contract count preservation.
- **HTTP endpoint tests (17):** auth gating (3), validation (8), request model (4), response model (2).

## Files Changed

- `app/services/execution/order_pipeline.py` — added `submit_manual()` method
- `app/services/api_gateway/routers/execution_router.py` — added POST /manual endpoint + 5 response models
- `tests/unit/test_order_pipeline.py` — added `TestSubmitManual` class (4 tests)
- `tests/unit/test_manual_endpoint.py` — new file (17 tests)

## Open Questions

- `manual_order_handler` must be wired in the production lifespan (requires DB session for account lookup + pipeline construction). Currently only injectable via `app.state` — production wiring deferred to when DB is available in lifespan.
