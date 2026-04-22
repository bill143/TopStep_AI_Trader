# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - agent graph tests
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Agent graph tests - default behaviour + custom nodes + contract enforcement."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.contracts.agents import AgentDecision
from app.services.agents.graph import AgentGraph, GraphState


class TestDefaultGraph:
    @pytest.mark.asyncio
    async def test_default_graph_emits_hold(self):
        graph = AgentGraph()
        result = await graph.run(
            account_id=uuid4(), symbol="NQ", timeframe_minutes=5,
        )
        assert isinstance(result.decision, AgentDecision)
        assert result.decision.direction == "hold"
        assert result.decision.target_size_contracts == 0
        assert "no_llm_wired" in result.decision.risk_flags

    @pytest.mark.asyncio
    async def test_state_carries_run_id(self):
        graph = AgentGraph()
        result = await graph.run(
            account_id=uuid4(), symbol="MES", timeframe_minutes=1,
        )
        assert result.state.run_id == result.decision.run_id


class TestCustomNodes:
    @pytest.mark.asyncio
    async def test_custom_trader_overrides_default(self):
        async def long_trader(state: GraphState) -> GraphState:
            state.decision = AgentDecision(
                run_id=state.run_id,
                account_id=state.account_id,
                symbol=state.symbol,
                direction="long",
                confidence=Decimal("0.75"),
                target_size_contracts=1,
                rationale="custom trader",
                risk_flags=(),
                timeframe_minutes=state.timeframe_minutes,
                debate_transcript_id=None,
                emitted_at=datetime.now(timezone.utc),
            )
            return state

        graph = AgentGraph(trader=long_trader)
        result = await graph.run(
            account_id=uuid4(), symbol="ES", timeframe_minutes=5,
        )
        assert result.decision.direction == "long"
        assert result.decision.confidence == Decimal("0.75")

    @pytest.mark.asyncio
    async def test_debate_rounds_bounded(self):
        calls = {"bull": 0, "bear": 0}

        async def bull(state):
            calls["bull"] += 1; return state

        async def bear(state):
            calls["bear"] += 1; return state

        graph = AgentGraph(
            bull_researcher=bull,
            bear_researcher=bear,
            max_debate_rounds=3,
        )
        await graph.run(account_id=uuid4(), symbol="NQ", timeframe_minutes=5)
        assert calls == {"bull": 3, "bear": 3}

    @pytest.mark.asyncio
    async def test_portfolio_manager_can_veto(self):
        async def pm_flat(state: GraphState) -> GraphState:
            if state.decision is not None:
                state.decision = state.decision.model_copy(
                    update={"direction": "flat", "target_size_contracts": 0}
                )
            return state

        graph = AgentGraph(portfolio_manager=pm_flat)
        result = await graph.run(account_id=uuid4(), symbol="MES", timeframe_minutes=1)
        assert result.decision.direction == "flat"


class TestContractEnforcement:
    @pytest.mark.asyncio
    async def test_missing_decision_raises(self):
        async def trader_noop(state):  # doesn't set state.decision
            return state

        graph = AgentGraph(trader=trader_noop)
        with pytest.raises(RuntimeError):
            await graph.run(account_id=uuid4(), symbol="NQ", timeframe_minutes=5)

    def test_zero_debate_rejected(self):
        with pytest.raises(ValueError):
            AgentGraph(max_debate_rounds=0)
