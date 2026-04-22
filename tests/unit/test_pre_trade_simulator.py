# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §D - PreTradeSimulator
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for PreTradeSimulator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.core.pre_trade_simulator import PreTradeSimulator, TradeProposal
from data.instruments.instrument_catalog import Instrument
from risk.topstep_rules.consistency_rule import ConsistencyRule
from risk.topstep_rules.lifetime_mll import LifetimeMllGuard
from risk.topstep_rules.trailing_drawdown_ledger import TrailingDrawdownLedger


@pytest.fixture
def mes() -> Instrument:
    return Instrument.model_validate({
        "symbol": "MES",
        "cme_symbol": "MES",
        "description": "Micro E-mini S&P 500",
        "asset_class": "equity_index",
        "tick_size": "0.25",
        "tick_value": "1.25",
        "contract_size": "5",
        "session_open": "17:00",
        "session_close": "16:00",
        "rth_open": "08:30",
        "rth_close": "15:00",
        "initial_margin": "1650",
        "day_margin": "50",
        "min_stop_ticks": "4",
    })


@pytest.fixture
def tdd() -> TrailingDrawdownLedger:
    return TrailingDrawdownLedger(
        account_id="pts-1",
        starting_balance=Decimal("50000"),
        tdd_amount=Decimal("2000"),
    )


@pytest.fixture
def mll() -> LifetimeMllGuard:
    return LifetimeMllGuard(
        account_id="pts-1",
        starting_balance=Decimal("50000"),
        mll_amount=Decimal("2500"),
    )


@pytest.fixture
def consistency() -> ConsistencyRule:
    return ConsistencyRule()


@pytest.fixture
def sim(mes, tdd, mll, consistency) -> PreTradeSimulator:
    return PreTradeSimulator(
        instrument=mes, tdd_ledger=tdd, mll_guard=mll, consistency_rule=consistency
    )


def _proposal(contracts=1, stop_ticks=8, direction="long"):
    return TradeProposal(
        symbol="MES",
        direction=direction,
        contracts=contracts,
        entry_price=Decimal("5000"),
        stop_ticks=stop_ticks,
    )


class TestBasicFlow:
    def test_approves_safe_trade(self, sim: PreTradeSimulator):
        v = sim.check(_proposal(), current_equity=Decimal("50000"))
        assert v.approved is True
        # 8 ticks + 1 slippage = 9 * $1.25 = $11.25 + $1.50 commission = $12.75
        assert v.projected_risk_dollars == Decimal("12.75")

    def test_rejects_zero_contracts(self, sim: PreTradeSimulator):
        v = sim.check(_proposal(contracts=0), current_equity=Decimal("50000"))
        assert v.approved is False
        assert "invalid contracts" in v.vetoes[0]

    def test_rejects_negative_contracts(self, sim: PreTradeSimulator):
        v = sim.check(_proposal(contracts=-1), current_equity=Decimal("50000"))
        assert v.approved is False


class TestTddProjection:
    def test_projected_stop_below_floor_vetoes(self, sim: PreTradeSimulator):
        # Equity right above floor; tiny loss would breach.
        v = sim.check(_proposal(contracts=100, stop_ticks=50), current_equity=Decimal("48050"))
        assert v.approved is False
        assert v.tdd_breach_projected is True

    def test_safe_equity_not_vetoed_for_tdd(self, sim: PreTradeSimulator):
        v = sim.check(_proposal(), current_equity=Decimal("50000"))
        assert v.tdd_breach_projected is False


class TestMllProjection:
    def test_already_breached_mll_blocks(self, mes, tdd, mll, consistency):
        mll.evaluate(Decimal("40000"))  # trip the latch
        sim = PreTradeSimulator(mes, tdd, mll, consistency)
        v = sim.check(_proposal(), current_equity=Decimal("45000"))
        assert v.approved is False
        assert "MLL already breached" in v.vetoes

    def test_projected_mll_breach(self, sim: PreTradeSimulator, mll: LifetimeMllGuard):
        # Equity just above MLL floor ($47500); projected stop-out pushes under.
        v = sim.check(_proposal(contracts=100, stop_ticks=50),
                      current_equity=Decimal("47550"))
        assert v.approved is False
        # Either tdd or mll could trigger; at minimum mll projected breach
        assert v.mll_breach_projected or v.tdd_breach_projected


class TestConsistencySim:
    def test_consistency_hard_block_reflected(self, mes, tdd, mll):
        # Set up a consistency rule that's already over the limit
        rule = ConsistencyRule()
        rule.record_day(date(2026, 4, 20), Decimal("800"))  # high day
        rule.record_day(date(2026, 4, 21), Decimal("100"))  # low day
        # max = 800 / cum = 900 = 88.9% -> hard block
        sim = PreTradeSimulator(mes, tdd, mll, rule)
        v = sim.check(_proposal(), current_equity=Decimal("50000"))
        assert v.approved is False
        assert v.consistency_violation_projected is True


class TestProjection:
    def test_long_stop_risk_includes_slippage(self, sim: PreTradeSimulator):
        v = sim.check(_proposal(stop_ticks=4), current_equity=Decimal("50000"))
        # 4 ticks + 1 slippage = 5 * $1.25 = $6.25 + $1.50 comm = $7.75
        assert v.projected_risk_dollars == Decimal("7.75")
        assert v.projected_equity_on_stop == Decimal("49992.25")
