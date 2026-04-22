"""News analyst NodeFn — real LLM-wired (Step 4B-1)."""

from __future__ import annotations

import logging
from typing import Any

from app.services.agents.graph import GraphState
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    RunBudget,
    StructuredOutputError,
)
from app.services.agents.prompts import news_analyst as spec


log = logging.getLogger(__name__)


def make_news_analyst_node(
    *,
    router: HardenedLLMRouter,
    model: str,
    budget: RunBudget | None = None,
    context_builder=None,  # type: ignore[no-untyped-def]
):
    async def node(state: GraphState) -> GraphState:
        context: dict[str, Any] = {"symbol": state.symbol}
        if context_builder is not None:
            context.update(await context_builder(state, state.features))
        else:
            context.setdefault("now_utc", state.features.get("now_utc"))
            context.setdefault("recent_news", state.features.get("recent_news", []))
            context.setdefault("upcoming_events", state.features.get("upcoming_events", []))
            context.setdefault("in_blackout", state.features.get("in_blackout", False))
            context.setdefault("blackout_hit", state.features.get("blackout_hit"))

        try:
            note = await router.acomplete_structured(
                system=spec.SYSTEM_PROMPT,
                user=spec.build_user_prompt(context),
                model=model,
                schema=spec.OUTPUT_SCHEMA,
                budget=budget,
                run_id=state.run_id,
                node_label="news_analyst",
            )
        except StructuredOutputError as exc:
            log.warning("news_analyst parse failed: %s", exc)
            state.errors.append(f"news_analyst:{exc}")
            return state

        state.analyst_outputs["news_analyst"] = note.model_dump_json()
        state.features.setdefault("analyst_notes", []).append(note.model_dump(mode="json"))
        return state

    return node
