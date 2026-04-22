# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §D - pre-trade simulator composes Step-1 rules
# Source repos NOT copied.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Pre-trade simulator.

Projects the worst-case equity of a proposed trade (fill at entry, stop-loss
hits immediately, one full commission round-trip) and checks that projection
against the Step-1 rules - TDD, MLL, consistency - before letting the signal
reach the execution layer.

This is the final gate before an order goes out. The call site looks like:

    verdict = sim.check(proposal)
    if not verdict.approved:
        event_bus.publish(Event(type=PRE_TRADE_VERDICT, payload=verdict))
        return  # do NOT submit

The simulator is a pure function of its inputs; it never mutates the ledgers
(that only happens after a real fill).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal

from data.instruments.instrument_catalog import Instrument
from risk.topstep_rules.consistency_rule import (
    ConsistencyAction,
    ConsistencyRule,
)
from risk.topstep_rules.lifetime_mll import LifetimeMllGuard
from risk.topstep_rules.trailing_drawdown_ledger import TrailingDrawdownLedger

Direction = Literal["long", "short"]


@dataclass(frozen=True)
class TradeProposal:
    symbol: str
    direction: Direction
    contracts: int
    entry_price: Decimal
    stop_ticks: int
    strategy_id: str = ""
    # per-contract round-trip commission in USD (e.g. Decimal("1.50"))
    commission_per_contract: Decimal = Decimal("1.50")
    slippage_ticks: int = 1


@dataclass
class PreTradeVerdict:
    approved: bool
    proposal: TradeProposal
    projected_equity_on_stop: Decimal
    projected_risk_dollars: Decimal
    tdd_breach_projected: bool = False
    mll_breach_projected: bool = False
    consistency_violation_projected: bool = False
    vetoes: list[str] = field(default_factory=list)
    evaluated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def as_reason(self) -> str:
        if self.approved:
            return "approved"
        return "; ".join(self.vetoes) if self.vetoes else "blocked (no reason recorded)"


class PreTradeSimulator:
    """Composes Step-1 rules into a single pre-trade veto gate.

    Parameters
    ----------
    instrument:
        Instrument spec (tick size + tick value).
    tdd_ledger:
        Per-account TrailingDrawdownLedger. Its state is READ, not mutated.
    mll_guard:
        Per-account LifetimeMllGuard. Its breach-latch is checked but not advanced.
    consistency_rule:
        Per-account ConsistencyRule. A *simulate* call is made; ``record_day`` is not touched.
    current_equity:
        Current account equity - used to compute the projection.
    today:
        Today's trading date (for consistency-rule simulation).
    """

    def __init__(
        self,
        instrument: Instrument,
        tdd_ledger: TrailingDrawdownLedger,
        mll_guard: LifetimeMllGuard,
        consistency_rule: ConsistencyRule,
    ) -> None:
        self._instrument = instrument
        self._tdd = tdd_ledger
        self._mll = mll_guard
        self._consistency = consistency_rule

    def _projected_equity_on_stop(
        self, current_equity: Decimal, proposal: TradeProposal
    ) -> tuple[Decimal, Decimal]:
        """Return (projected_equity, risk_dollars) assuming immediate stop-out.

        risk_dollars includes tick loss + slippage + commission round-trip.
        """
        per_tick_risk = self._instrument.tick_value
        loss_ticks = Decimal(proposal.stop_ticks + proposal.slippage_ticks)
        loss = loss_ticks * per_tick_risk * Decimal(proposal.contracts)
        commission = proposal.commission_per_contract * Decimal(proposal.contracts)
        total_risk = loss + commission
        return current_equity - total_risk, total_risk

    def check(
        self,
        proposal: TradeProposal,
        current_equity: Decimal,
        today: date | None = None,
    ) -> PreTradeVerdict:
        """Simulate and return a PreTradeVerdict. No state is mutated."""
        if proposal.contracts <= 0:
            return PreTradeVerdict(
                approved=False,
                proposal=proposal,
                projected_equity_on_stop=current_equity,
                projected_risk_dollars=Decimal("0"),
                vetoes=[f"invalid contracts {proposal.contracts}"],
            )

        projected_eq, risk_dollars = self._projected_equity_on_stop(current_equity, proposal)
        vetoes: list[str] = []

        # TDD projection: the ledger's current floor is stable (we don't call update_equity).
        current_floor = self._tdd.current_floor
        tdd_breach = projected_eq <= current_floor
        if tdd_breach:
            vetoes.append(
                f"TDD breach projected: projected_equity={projected_eq} <= floor={current_floor}"
            )

        # MLL projection: if already breached, block. If would-be-breached, block.
        mll_already = self._mll.breached
        mll_floor = self._mll.floor
        mll_projected = projected_eq <= mll_floor
        mll_breach = mll_already or mll_projected
        if mll_already:
            vetoes.append("MLL already breached")
        elif mll_projected:
            vetoes.append(
                f"MLL breach projected: projected_equity={projected_eq} <= mll_floor={mll_floor}"
            )

        # Consistency projection: use simulate() so no day record is written.
        day = today or datetime.now(timezone.utc).date()
        consistency_verdict = self._consistency.simulate(day, Decimal("0"))
        # Non-profitable proposal, no change; but if the consistency rule is already
        # failing, we block. This is a soft-check reflecting current state, not the
        # trade itself - a profitable trade that pushes share higher is caught by the
        # post-trade write in the caller.
        cons_breach = consistency_verdict.action is ConsistencyAction.HARD_BLOCK
        if cons_breach:
            vetoes.append(f"consistency rule: {consistency_verdict.reason}")

        approved = not vetoes
        return PreTradeVerdict(
            approved=approved,
            proposal=proposal,
            projected_equity_on_stop=projected_eq,
            projected_risk_dollars=risk_dollars,
            tdd_breach_projected=tdd_breach,
            mll_breach_projected=mll_breach,
            consistency_violation_projected=cons_breach,
            vetoes=vetoes,
        )
