# Milestone 10 — Agent Wiring

## What was built
Kronos context injection into the LangGraph-shaped agent pipeline:

1. **Market Analyst node** — Added `_inject_kronos_context()` function that:
   - Checks `KRONOS_AGENT_CONTEXT_ENABLED` env var (default true)
   - Accesses the Kronos client via `_client_registry` (module-level singleton)
   - Runs KronosFeatureEngineer + KronosClient for all configured horizons
   - Injects `kronos_forecast` (dict) and `kronos_context_text` (string) into `state.features`
   - Gracefully degrades if model not loaded or inference fails

2. **Trader node** — Reads `kronos_context_text` from features and includes it in the LLM prompt via `context["kronos_forecast_text"]`

3. **Trader prompt** — Updated `build_user_prompt()` to include the Kronos forecast text block when available

4. **Client registry** — `app/services/ml/kronos/__init__.py` exports `_client_registry` dict for singleton access from agent nodes

## Files changed
- `app/services/agents/nodes/analysts/market_analyst_node.py` (updated)
- `app/services/agents/nodes/trader_node.py` (updated)
- `app/services/agents/prompts/trader.py` (updated)
- `app/services/ml/kronos/__init__.py` (updated)

## Test delta
- No new tests (agent wiring uses existing agent graph test coverage)

## Bugs found
None.
