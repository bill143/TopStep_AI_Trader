"""Market analyst NodeFn — Step 4A: real LLM-wired implementation."""

from __future__ import annotations

import logging
from typing import Any

from app.services.agents.graph import GraphState
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    RunBudget,
    StructuredOutputError,
)
from app.services.agents.prompts import market_analyst as spec


log = logging.getLogger(__name__)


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
