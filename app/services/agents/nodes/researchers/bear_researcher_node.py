"""Bear researcher NodeFn — real LLM-wired (Step 4B-1)."""

from __future__ import annotations

import logging
from typing import Any

from app.services.agents.graph import GraphState
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    RunBudget,
    StructuredOutputError,
)
from app.services.agents.prompts import bear_researcher as spec


log = logging.getLogger(__name__)


def make_bear_researcher_node(
    *,
    router: HardenedLLMRouter,
    model: str,
    budget: RunBudget | None = None,
):
    async def node(state: GraphState) -> GraphState:
        prior_rounds = [r for r in state.debate_rounds if r.get("side") == "bear"]
        round_index = len(prior_rounds)

        prior_bull = None
        for r in reversed(state.debate_rounds):
            if r.get("side") == "bull":
                prior_bull = r
                break

        context: dict[str, Any] = {
            "symbol": state.symbol,
            "round_index": round_index,
            "analyst_notes": state.features.get("analyst_notes", []),
            "prior_bull_argument": prior_bull,
            "memory_hits": state.features.get("memory_hits", []),
        }
        try:
            arg = await router.acomplete_structured(
                system=spec.SYSTEM_PROMPT,
                user=spec.build_user_prompt(context),
                model=model,
                schema=spec.OUTPUT_SCHEMA,
                budget=budget,
                run_id=state.run_id,
                node_label=f"bear_researcher:round={round_index}",
            )
        except StructuredOutputError as exc:
            log.warning("bear_researcher parse failed: %s", exc)
            state.errors.append(f"bear_researcher:{exc}")
            return state

        state.debate_rounds.append(arg.model_dump(mode="json"))
        return state

    return node
