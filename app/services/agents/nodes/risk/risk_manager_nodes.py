"""Risk-manager persona NodeFns — Lewis / Damian / Joe.

Each persona runs a separate LLM call with its own system prompt from the
shared ``risk_manager`` spec module. All three outputs are collected on
``state.features['risk_verdicts']`` so the Portfolio Manager sees them.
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
from app.services.agents.prompts import risk_manager as spec


log = logging.getLogger(__name__)


def _make_persona_node(
    persona_key: str,
    *,
    router: HardenedLLMRouter,
    model: str,
    budget: RunBudget | None,
    account_state_builder=None,  # type: ignore[no-untyped-def]
):
    system_prompt, build_user = spec.PERSONA_SPECS[persona_key]

    async def node(state: GraphState) -> GraphState:
        context: dict[str, Any] = {
            "symbol": state.symbol,
            "proposal": state.features.get("trader_proposal", {}),
            "account_state": (
                await account_state_builder(state) if account_state_builder else {}
            ),
        }
        try:
            verdict = await router.acomplete_structured(
                system=system_prompt,
                user=build_user(context),
                model=model,
                schema=spec.OUTPUT_SCHEMA,
                budget=budget,
                run_id=state.run_id,
                node_label=f"risk_manager:{persona_key}",
            )
        except StructuredOutputError as exc:
            log.warning("risk_manager[%s] parse failed: %s", persona_key, exc)
            state.errors.append(f"risk_manager[{persona_key}]:{exc}")
            return state

        state.features.setdefault("risk_verdicts", []).append(
            verdict.model_dump(mode="json")
        )
        state.risk_debate_rounds.append({"persona": persona_key, "vote": verdict.vote})
        return state

    return node


def make_risk_manager_nodes(
    *,
    router: HardenedLLMRouter,
    model: str,
    budget: RunBudget | None = None,
    account_state_builder=None,  # type: ignore[no-untyped-def]
) -> tuple:
    """Return a 3-tuple of NodeFns in Lewis/Damian/Joe order."""
    return (
        _make_persona_node("lewis_conservative", router=router, model=model,
                           budget=budget, account_state_builder=account_state_builder),
        _make_persona_node("damian_balanced", router=router, model=model,
                           budget=budget, account_state_builder=account_state_builder),
        _make_persona_node("joe_aggressive", router=router, model=model,
                           budget=budget, account_state_builder=account_state_builder),
    )
