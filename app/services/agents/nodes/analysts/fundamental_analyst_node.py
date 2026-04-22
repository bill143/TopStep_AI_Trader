"""Fundamental analyst NodeFn — real LLM-wired (Step 4B-1)."""

from __future__ import annotations

import logging
from typing import Any

from app.services.agents.graph import GraphState
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    RunBudget,
    StructuredOutputError,
)
from app.services.agents.prompts import fundamental_analyst as spec


log = logging.getLogger(__name__)


def make_fundamental_analyst_node(
    *,
    router: HardenedLLMRouter,
    model: str,
    budget: RunBudget | None = None,
    context_builder=None,  # type: ignore[no-untyped-def]
):
    """NodeFn that calls the LLM with the Fundamental Analyst prompt spec."""

    async def node(state: GraphState) -> GraphState:
        context: dict[str, Any] = {
            "symbol": state.symbol,
            "asset_class": state.features.get("asset_class", "unknown"),
        }
        if context_builder is not None:
            context.update(await context_builder(state, state.features))
        else:
            for key in ("macro_regime", "cot_positioning", "seasonality",
                        "term_structure", "correlations"):
                context.setdefault(key, state.features.get(key, {}))

        try:
            note = await router.acomplete_structured(
                system=spec.SYSTEM_PROMPT,
                user=spec.build_user_prompt(context),
                model=model,
                schema=spec.OUTPUT_SCHEMA,
                budget=budget,
                run_id=state.run_id,
                node_label="fundamental_analyst",
            )
        except StructuredOutputError as exc:
            log.warning("fundamental_analyst parse failed: %s", exc)
            state.errors.append(f"fundamental_analyst:{exc}")
            return state

        state.analyst_outputs["fundamental_analyst"] = note.model_dump_json()
        state.features.setdefault("analyst_notes", []).append(note.model_dump(mode="json"))
        return state

    return node
