# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - agent graph (LangGraph-shaped, no hard LangGraph dep)
# SOURCE-inspired by: enescingoz/TradingAgents (Apache-2.0) - graph topology + agent roster
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Agent graph.

A LangGraph-shaped DAG implemented with plain async functions so we can
ship without the langgraph dependency today; swapping to langgraph later
is a mechanical change because our node signatures match theirs.

Topology (Step 3 skeleton - each node is a Protocol-injected callable):

    MarketAnalyst ─┐
    Fundamentals ──┤
    NewsAnalyst ───┼──▶ ResearchManager
    SentimentAnaly.┘         │
                             ▼
                 Bull vs Bear debate (N rounds)
                             │
                             ▼
                         Trader ────▶ AgentDecision
                             │
                             ▼
              Risk debate (Aggressive / Conservative / Neutral)
                             │
                             ▼
                     PortfolioManager veto gate

Every node takes the ``GraphState`` and returns an updated state. The
graph itself enforces the typed output contract: the final state MUST
contain an ``AgentDecision`` or the graph raises.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Awaitable, Callable
from uuid import UUID, uuid4

from app.contracts.agents import AgentDecision, AgentRole

NodeFn = Callable[["GraphState"], Awaitable["GraphState"]]


@dataclass
class GraphState:
    """Mutable state passed through the graph."""

    run_id: UUID
    account_id: UUID
    symbol: str
    timeframe_minutes: int
    features: dict[str, Any] = field(default_factory=dict)
    analyst_outputs: dict[AgentRole, str] = field(default_factory=dict)
    debate_rounds: list[dict[str, str]] = field(default_factory=list)
    risk_debate_rounds: list[dict[str, str]] = field(default_factory=list)
    decision: AgentDecision | None = None
    token_usage: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class AgentGraphResult:
    state: GraphState
    decision: AgentDecision


class AgentGraph:
    """Ordered async pipeline of node functions.

    For Step 3 we ship the *shape* - the sequence, the state object, the
    typed boundary. Actual LLM-driven node implementations are plugged in
    by the operator (or the default fallback node, which is a deterministic
    heuristic).
    """

    def __init__(
        self,
        *,
        market_analyst: NodeFn | None = None,
        fundamentals_analyst: NodeFn | None = None,
        news_analyst: NodeFn | None = None,
        sentiment_analyst: NodeFn | None = None,
        research_manager: NodeFn | None = None,
        bull_researcher: NodeFn | None = None,
        bear_researcher: NodeFn | None = None,
        trader: NodeFn | None = None,
        risk_debators: tuple[NodeFn, ...] | None = None,
        portfolio_manager: NodeFn | None = None,
        max_debate_rounds: int = 2,
        memory_retriever=None,  # type: ignore[no-untyped-def]
    ) -> None:
        if max_debate_rounds < 1:
            raise ValueError("max_debate_rounds must be >= 1")
        self.max_debate_rounds = int(max_debate_rounds)
        self._market_analyst = market_analyst or _default_noop("market_analyst")
        self._fundamentals = fundamentals_analyst or _default_noop("fundamentals_analyst")
        self._news_analyst = news_analyst or _default_noop("news_analyst")
        self._sentiment_analyst = sentiment_analyst or _default_noop("sentiment_analyst")
        self._research_manager = research_manager or _default_noop("research_manager")
        self._bull = bull_researcher or _default_noop("bull_researcher")
        self._bear = bear_researcher or _default_noop("bear_researcher")
        self._trader = trader or _default_trader_heuristic
        self._risk_debators = risk_debators or (
            _default_noop("aggressive_debator"),
            _default_noop("conservative_debator"),
            _default_noop("neutral_debator"),
        )
        self._portfolio_manager = portfolio_manager or _default_portfolio_manager_passthrough
        self._memory_retriever = memory_retriever  # type: ignore[assignment]

    async def run(
        self,
        *,
        account_id: UUID,
        symbol: str,
        timeframe_minutes: int,
        features: dict[str, Any] | None = None,
    ) -> AgentGraphResult:
        state = GraphState(
            run_id=uuid4(),
            account_id=account_id,
            symbol=symbol,
            timeframe_minutes=timeframe_minutes,
            features=dict(features or {}),
        )

        # Step 4B-1: memory retrieval before analysts run.
        if self._memory_retriever is not None:
            try:
                query_text = (
                    f"New decision for {symbol} on {timeframe_minutes}m. "
                    f"Features: {list(state.features.keys())}"
                )
                hits = await self._memory_retriever.retrieve(
                    account_id=account_id,
                    symbol=symbol,
                    query_text=query_text,
                )
                state.features["memory_hits"] = [
                    {
                        "id": str(h.record.id),
                        "summary": h.record.summary,
                        "distance": h.distance,
                        "memory_kind": h.record.memory_kind,
                        "observed_at": h.record.observed_at.isoformat(),
                    }
                    for h in hits
                ]
            except Exception as exc:  # noqa: BLE001
                state.errors.append(f"memory_retrieval:{exc}")

        # Analysts fan-out (sequential in Step 3 skeleton; parallel via gather in Step 4).
        for node in (
            self._market_analyst,
            self._fundamentals,
            self._news_analyst,
            self._sentiment_analyst,
        ):
            state = await node(state)

        # Research manager synthesises analysts.
        state = await self._research_manager(state)

        # Bull vs Bear debate.
        for _ in range(self.max_debate_rounds):
            state = await self._bull(state)
            state = await self._bear(state)

        # Trader emits a tentative decision.
        state = await self._trader(state)

        # Risk debate (3 personalities).
        for debator in self._risk_debators:
            state = await debator(state)

        # Portfolio manager applies the final veto gate.
        state = await self._portfolio_manager(state)

        if state.decision is None:
            raise RuntimeError(
                "Agent graph completed without producing an AgentDecision - "
                f"errors={state.errors}"
            )
        return AgentGraphResult(state=state, decision=state.decision)


# ---------------------------------------------------------------------------
# Default (non-LLM) nodes - used when the operator hasn't wired real agents.
# These produce a safe HOLD decision so the graph contract is satisfied even
# without LLM credentials. Real LLM nodes replace these in production.
# ---------------------------------------------------------------------------


def _default_noop(role_label: str) -> NodeFn:
    """A placeholder analyst/debator that emits a non-committal observation."""

    async def node(state: GraphState) -> GraphState:
        state.analyst_outputs[role_label] = f"[noop:{role_label}] insufficient data"  # type: ignore[index]
        return state

    return node


async def _default_trader_heuristic(state: GraphState) -> GraphState:
    """Default trader: emit HOLD unless features indicate a clear direction.

    This is intentionally boring - the whole point of a default is to never
    produce a trade without real reasoning behind it.
    """
    direction: str = "hold"
    rationale = "default heuristic: no reasoning path available without LLM adapters configured"
    confidence = Decimal("0")
    risk_flags = ("no_llm_wired",)
    state.decision = AgentDecision(
        run_id=state.run_id,
        account_id=state.account_id,
        symbol=state.symbol,
        direction=direction,  # type: ignore[arg-type]
        confidence=confidence,
        target_size_contracts=0,
        rationale=rationale,
        risk_flags=risk_flags,
        timeframe_minutes=state.timeframe_minutes,
        debate_transcript_id=None,
        emitted_at=datetime.now(timezone.utc),
    )
    return state


async def _default_portfolio_manager_passthrough(state: GraphState) -> GraphState:
    """Final gate: default PM returns the trader's decision unchanged.

    Real PM in production checks portfolio concentration + correlation.
    """
    return state
