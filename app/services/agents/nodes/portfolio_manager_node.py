"""Portfolio Manager NodeFn — Step 4A: real LLM-wired final-veto gate."""

from __future__ import annotations

import logging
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
from app.services.agents.prompts import portfolio_manager as spec


log = logging.getLogger(__name__)


def make_portfolio_manager_node(
    *,
    router: HardenedLLMRouter,
    model: str,
    budget: RunBudget | None = None,
    account_state_builder=None,  # type: ignore[no-untyped-def]
    portfolio_state_builder=None,  # type: ignore[no-untyped-def]
):
    """Return an async NodeFn that produces the final AgentDecision."""

    async def node(state: GraphState) -> GraphState:
        context: dict[str, Any] = {
            "symbol": state.symbol,
            "timeframe_minutes": state.timeframe_minutes,
            "run_id": str(state.run_id),
            "account_id": str(state.account_id),
            "trader_proposal": state.features.get("trader_proposal", {}),
            "risk_verdicts": state.features.get("risk_verdicts", []),
            "account_state": (
                await account_state_builder(state) if account_state_builder else {}
            ),
            "portfolio_state": (
                await portfolio_state_builder(state) if portfolio_state_builder else {}
            ),
        }
        user = spec.build_user_prompt(context)
        try:
            decision = await router.acomplete_structured(
                system=spec.SYSTEM_PROMPT,
                user=user,
                model=model,
                schema=spec.OUTPUT_SCHEMA,
                budget=budget,
                run_id=state.run_id,
                node_label="portfolio_manager",
            )
        except StructuredOutputError as exc:
            log.warning("portfolio_manager: structured parse failed: %s", exc)
            state.errors.append(f"portfolio_manager:{exc}")
            # Final safety: if PM fails, fall through to HOLD.
            state.decision = AgentDecision(
                run_id=state.run_id,
                account_id=state.account_id,
                symbol=state.symbol,
                direction="hold",
                confidence=Decimal("0"),
                target_size_contracts=0,
                rationale="pm_llm_parse_failed",
                risk_flags=("pm_llm_parse_failed",),
                timeframe_minutes=state.timeframe_minutes,
                debate_transcript_id=None,
                emitted_at=datetime.now(timezone.utc),
            )
            return state

        # PM is the final authority.
        state.decision = decision
        return state

    return node
