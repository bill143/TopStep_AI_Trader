"""Market analyst NodeFn — Step 4A: real LLM-wired implementation."""

from __future__ import annotations

import logging
import os
from typing import Any

from app.services.agents.graph import GraphState
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    RunBudget,
    StructuredOutputError,
)
from app.services.agents.prompts import market_analyst as spec


log = logging.getLogger(__name__)


async def _inject_kronos_context(state: GraphState) -> None:
    """Inject Kronos forecast into state.features if enabled and available.

    Gated behind env var KRONOS_AGENT_CONTEXT_ENABLED (default true).
    If the Kronos client is not loaded or inference fails, the node
    proceeds without the forecast — it's supplementary, not blocking.
    """
    enabled = os.environ.get("KRONOS_AGENT_CONTEXT_ENABLED", "true").lower() == "true"
    if not enabled:
        return
    if state.features.get("kronos_forecast") is not None:
        return  # Already injected by a prior step.

    try:
        from app.services.ml.kronos.client import KronosClient
        from app.services.ml.kronos.features import KronosFeatureEngineer
        from app.services.ml.kronos.formatter import KronosContextFormatter

        # Access the client singleton if available.
        # In production, the lifespan hook sets this on app.state; for the
        # agent graph running standalone, we check a module-level registry.
        from app.services.ml.kronos import _client_registry

        client: KronosClient | None = _client_registry.get("default")
        if client is None or not client.is_loaded:
            return

        bars = state.features.get("recent_bars", [])
        if not bars or len(bars) < 30:
            return

        engineer = KronosFeatureEngineer()
        tf_str = f"{state.timeframe_minutes}m"
        horizons = os.environ.get("KRONOS_PREDICTION_HORIZONS", "15m,1h,4h").split(",")

        predictions = []
        for horizon in horizons:
            try:
                df, x_ts, y_ts, pred_len = engineer.prepare(
                    bars, timeframe=tf_str, horizon=horizon.strip()
                )
                pred = await client.predict(
                    df, x_ts, y_ts, pred_len,
                    horizon=horizon.strip(), timeframe=tf_str,
                )
                predictions.append(pred)
            except Exception:
                log.debug("kronos forecast for %s failed", horizon, exc_info=True)

        if predictions:
            # Inject the single-prediction dict for the prompt (first horizon).
            state.features["kronos_forecast"] = (
                KronosContextFormatter.render_single(predictions[0])
            )
            # Also store full rendered text for the trader.
            state.features["kronos_context_text"] = (
                KronosContextFormatter.render(predictions, symbol=state.symbol)
            )
    except ImportError:
        log.debug("kronos modules not available — skipping forecast injection")
    except Exception:
        log.warning("kronos context injection failed", exc_info=True)


def make_market_analyst_node(
    *,
    router: HardenedLLMRouter,
    model: str,
    budget: RunBudget | None = None,
    context_builder=None,  # type: ignore[no-untyped-def]
):
    """Return an async NodeFn that calls the LLM and stores an AnalystNote on state.

    ``context_builder`` (optional callable): ``(state, features) -> dict`` that
    enriches the prompt context with indicators, recent bars, forecast, and
    memory. The Step-3 default uses whatever is already in ``state.features``.
    """

    async def node(state: GraphState) -> GraphState:
        # Inject Kronos forecast into features before building the prompt.
        await _inject_kronos_context(state)

        context: dict[str, Any] = {
            "symbol": state.symbol,
            "timeframe_minutes": state.timeframe_minutes,
        }
        if context_builder is not None:
            context.update(await context_builder(state, state.features))
        else:
            # Use whatever features the orchestrator already loaded.
            context.setdefault("recent_bars", state.features.get("recent_bars", []))
            context.setdefault("indicators", state.features.get("indicators", {}))
            context.setdefault("kronos_forecast", state.features.get("kronos_forecast"))
            context.setdefault("recent_memory", state.features.get("recent_memory", []))

        user = spec.build_user_prompt(context)
        try:
            note = await router.acomplete_structured(
                system=spec.SYSTEM_PROMPT,
                user=user,
                model=model,
                schema=spec.OUTPUT_SCHEMA,
                budget=budget,
                run_id=state.run_id,
                node_label="market_analyst",
            )
        except StructuredOutputError as exc:
            log.warning("market_analyst: structured parse failed: %s", exc)
            state.errors.append(f"market_analyst:{exc}")
            # leave analyst_outputs empty → downstream nodes fall back to heuristic
            return state

        state.analyst_outputs["market_analyst"] = note.model_dump_json()
        # Also expose a structured handle for downstream nodes (not on the
        # public Protocol, but read via dict access; the graph is dataclass-based).
        state.features.setdefault("analyst_notes", []).append(note.model_dump(mode="json"))
        return state

    return node
