"""Trader NodeFn — Step 4A: real LLM-wired implementation."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from app.contracts.agents import AgentDecision
from app.services.agents.graph import GraphState
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    RunBudget,
    StructuredOutputError,
)
from app.services.agents.prompts import trader as spec


log = logging.getLogger(__name__)


def make_trader_node(
    *,
    router: HardenedLLMRouter,
    model: str,
    budget: RunBudget | None = None,
    account_state_builder=None,  # type: ignore[no-untyped-def]
):
    """Return an async NodeFn that synthesises the debate into an AgentDecision.

    The trader reads ``state.features['analyst_notes']`` (populated by the
    analyst nodes) and ``state.debate_rounds`` (populated by bull/bear), calls
    the LLM, and stores ``state.decision``.
    """

    async def node(state: GraphState) -> GraphState:
        context: dict[str, Any] = {
            "symbol": state.symbol,
            "timeframe_minutes": state.timeframe_minutes,
            "analyst_notes": state.features.get("analyst_notes", []),
            "debate_transcript": state.debate_rounds,
            "memory_hits": state.features.get("memory_hits", []),
            "account_state": (
                await account_state_builder(state) if account_state_builder else {}
            ),
        }
        # Inject Kronos context if available and enabled.
        kronos_enabled = os.environ.get(
            "KRONOS_AGENT_CONTEXT_ENABLED", "true"
        ).lower() == "true"
        kronos_text = state.features.get("kronos_context_text")
        if kronos_enabled and kronos_text:
            context["kronos_forecast_text"] = kronos_text

        user = spec.build_user_prompt(context)
        try:
            proposal = await router.acomplete_structured(
                system=spec.SYSTEM_PROMPT,
                user=user,
                model=model,
                schema=spec.OUTPUT_SCHEMA,
                budget=budget,
                run_id=state.run_id,
                node_label="trader",
            )
        except StructuredOutputError as exc:
            log.warning("trader: structured parse failed: %s", exc)
            state.errors.append(f"trader:{exc}")
            # Fallback: emit a safe HOLD so the graph contract is satisfied.
            state.decision = AgentDecision(
                run_id=state.run_id,
                account_id=state.account_id,
                symbol=state.symbol,
                direction="hold",
                confidence=Decimal("0"),
                target_size_contracts=0,
                rationale="trader_llm_parse_failed",
                risk_flags=("trader_llm_parse_failed",),
                timeframe_minutes=state.timeframe_minutes,
                debate_transcript_id=None,
                emitted_at=datetime.now(timezone.utc),
            )
            return state

        # Persist the trader proposal on the state so the PM node sees it.
        state.features["trader_proposal"] = proposal.model_dump(mode="json")

        # Also populate a tentative AgentDecision for downstream risk debators.
        # The PM node will override this with the final decision.
        state.decision = AgentDecision(
            run_id=state.run_id,
            account_id=state.account_id,
            symbol=state.symbol,
            direction=proposal.direction,
            confidence=proposal.confidence,
            target_size_contracts=proposal.target_size_contracts,
            rationale=proposal.rationale,
            risk_flags=tuple(proposal.risk_flags),
            timeframe_minutes=state.timeframe_minutes,
            debate_transcript_id=None,
            emitted_at=datetime.now(timezone.utc),
        )
        return state

    return node
