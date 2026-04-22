"""Bull researcher NodeFn — real LLM-wired (Step 4B-1).

Unlike the analyst nodes, this one is called once per debate round so the
factory returns a closure that accepts the current round index via the state.
"""

from __future__ import annotations

import logging
from typing import Any

from app.services.agents.graph import GraphState
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    RunBudget,
    StructuredOutputError,
)
from app.services.agents.prompts import bull_researcher as spec


log = logging.getLogger(__name__)


def make_bull_researcher_node(
    *,
    router: HardenedLLMRouter,
    model: str,
    budget: RunBudget | None = None,
):
    async def node(state: GraphState) -> GraphState:
        # Infer round index from existing debate entries on the bull side.
        prior_rounds = [r for r in state.debate_rounds if r.get("side") == "bull"]
        round_index = len(prior_rounds)

        # Prior bear argument = the latest bear entry (rebuttal target).
        prior_bear = None
        for r in reversed(state.debate_rounds):
            if r.get("side") == "bear":
                prior_bear = r
                break

        context: dict[str, Any] = {
            "symbol": state.symbol,
            "round_index": round_index,
            "analyst_notes": state.features.get("analyst_notes", []),
            "prior_bear_argument": prior_bear,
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
                node_label=f"bull_researcher:round={round_index}",
            )
        except StructuredOutputError as exc:
            log.warning("bull_researcher parse failed: %s", exc)
            state.errors.append(f"bull_researcher:{exc}")
            return state

        state.debate_rounds.append(arg.model_dump(mode="json"))
        return state

    return node
