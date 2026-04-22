# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 2 Phase 4 - end-to-end backtest (Fusion §G)
# Author: TopStep AI Trader project - Date: 2026-04-21

"""End-to-end backtest on synthetic NQ 1-minute data.

The test exercises every layer that ships in Step 2:
  * Instrument catalog + Decimal tick math        (Step 1)
  * TrailingDrawdownLedger, LifetimeMllGuard,
    ConsistencyRule                              (Step 1)
  * UnifiedKillSwitch                             (Step 1)
  * PhaseAwareSizer                               (Step 1)
  * PreTradeSimulator                             (Step 2)
  * BrokerSimulator                               (Step 2)
  * BacktestEngine + EventBus + AuditLog          (Step 2)
  * ComposedStrategy                              (Step 2)
  * Synthetic NQ fixture + CSV feed               (Step 2)

Success criteria
----------------
  1. Engine runs to completion without raising.
  2. >= 1 entry was attempted (i.e. the strategy was active).
  3. TopStep compliance was never breached (TDD headroom > 0 at all times).
  4. Audit log captured every fill and every engine boundary.
  5. Reported metrics are finite and consistent (ending equity matches
     starting + realised_pnl).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from app.core.engine import BacktestEngine, EngineResult
from app.core.pre_trade_simulator import PreTradeSimulator
from app.core.strategy_base import ComposedStrategy, StrategyContext
from compliance.topstep_audit_log import AuditEventKind, TopStepAuditLog
from data.feeds.csv_feed import CsvFeedConfig, iter_bars
from data.fixtures.nq_1m_sample import generate_nq_1m, write_nq_1m_csv
from data.instruments.instrument_catalog import load_catalog_from_yaml
from execution.paper.simulator import BrokerSimulator, SimConfig
from risk.kill_switch.unified_kill_switch import UnifiedKillSwitch
from risk.position_sizing.phase_aware_sizer import (
    AccountPhase,
    PhaseAwareSizer,
)
from risk.topstep_rules.consistency_rule import ConsistencyRule
from risk.topstep_rules.lifetime_mll import LifetimeMllGuard
from risk.topstep_rules.trailing_drawdown_ledger import TrailingDrawdownLedger


class MomentumCrossStrategy(ComposedStrategy):
    """Simple fast/slow close-cross on 1-min bars.

    Kept deliberately naive - this test verifies the PLUMBING works end to end.
    Performance is not the point; a realistic strategy lives in Step 3.
    """

    strategy_id = "momentum-cross-v1"

    def __init__(self) -> None:
        super().__init__()
        self._closes: list[Decimal] = []
        self._fast = 5
        self._slow = 20

    def _update(self, ctx: StrategyContext) -> None:
        self._closes.append(ctx.bar.close)
        # bound memory
        if len(self._closes) > 200:
            self._closes = self._closes[-100:]

    def _fast_slow(self) -> tuple[Decimal, Decimal] | None:
        if len(self._closes) < self._slow:
            return None
        fast_sum = sum(self._closes[-self._fast:], Decimal("0"))
        slow_sum = sum(self._closes[-self._slow:], Decimal("0"))
        return fast_sum / Decimal(self._fast), slow_sum / Decimal(self._slow)

    def on_candle(self, ctx: StrategyContext):  # override to update cache first
        self._update(ctx)
        return super().on_candle(ctx)

    def should_long(self, ctx: StrategyContext) -> bool:
        ma = self._fast_slow()
        return ma is not None and ma[0] > ma[1] + Decimal("2.0")

    def should_short(self, ctx: StrategyContext) -> bool:
        ma = self._fast_slow()
        return ma is not None and ma[0] < ma[1] - Decimal("2.0")


class _FakeBroker:
    async def cancel_all_working_orders(self) -> int: return 0
    async def flatten_all_positions(self) -> int: return 0


class _FakeMfa:
    def verify(self, authoriser: str, token: str) -> bool: return True


@pytest.fixture
def project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


class TestEndToEndBacktest:
    def test_full_backtest_runs_and_reports(self, project_root: Path, tmp_path: Path):
        # --- 1. Data ---------------------------------------------------
        bars = generate_nq_1m(
            datetime(2026, 4, 21, 13, 30, tzinfo=timezone.utc),
            n_bars=300,
            seed=42,
        )
        csv = tmp_path / "nq_1m.csv"
        write_nq_1m_csv(csv, bars)
        feed = list(iter_bars(CsvFeedConfig(path=csv, symbol="NQ", timeframe_minutes=1)))

        assert len(feed) == 300

        # --- 2. Instrument --------------------------------------------
        catalog = load_catalog_from_yaml(project_root / "config" / "symbols" / "topstep_instruments.yaml")
        nq = catalog.get("NQ")

        # --- 3. Risk layer (Step 1) -----------------------------------
        tdd = TrailingDrawdownLedger(
            account_id="e2e-nq",
            starting_balance=Decimal("50000"),
            tdd_amount=Decimal("3000"),
            db_path=":memory:",
        )
        mll = LifetimeMllGuard(
            account_id="e2e-nq",
            starting_balance=Decimal("50000"),
            mll_amount=Decimal("3500"),
        )
        consistency = ConsistencyRule()
        kill = UnifiedKillSwitch(broker=_FakeBroker(), mfa_verifier=_FakeMfa(),
                                 daily_loss_limit=Decimal("2000"))
        sizer = PhaseAwareSizer.for_phase(AccountPhase.FUNDED)

        # --- 4. Broker sim --------------------------------------------
        sim = BrokerSimulator(nq, starting_equity=Decimal("50000"),
                              config=SimConfig(commission_per_contract=Decimal("1.50")))

        # --- 5. Pre-trade simulator -----------------------------------
        pts = PreTradeSimulator(nq, tdd, mll, consistency)

        # --- 6. Audit log ---------------------------------------------
        audit = TopStepAuditLog(path=tmp_path / "audit.jsonl")

        # --- 7. Strategy ----------------------------------------------
        strat = MomentumCrossStrategy()

        # --- 8. Engine ------------------------------------------------
        engine = BacktestEngine(
            instrument=nq, strategy=strat, broker=sim, sizer=sizer,
            pre_trade=pts, tdd_ledger=tdd, kill_switch=kill, audit_log=audit,
        )
        result: EngineResult = engine.run(feed)

        # --- 9. Assertions ---------------------------------------------
        assert result.bars_processed == 300
        assert result.signals_emitted == 300
        # The MomentumCrossStrategy will emit at least one entry signal on seed=42 data.
        assert result.entries >= 1, "expected at least one entry - fixture should produce crosses"
        # Accounting integrity: ending = start + realised
        assert result.ending_equity == result.starting_equity + result.realised_pnl

        # TopStep compliance - trailing floor never breached
        final_snap = tdd.snapshot()
        assert not final_snap.breached, f"TDD breached during backtest: {final_snap}"

        # MLL latch never tripped
        assert not mll.breached, "Lifetime MLL should not trip on this fixture"

        # Kill-switch never tripped
        assert not kill.orders_blocked

        # Audit log captured: at minimum - engine_start, some order_filled, engine_stop
        assert audit.count(AuditEventKind.ENGINE_START) == 1
        assert audit.count(AuditEventKind.ENGINE_STOP) == 1
        assert audit.count(AuditEventKind.ORDER_FILLED) == len(result.fills)

        # Metrics are finite and self-consistent
        assert isinstance(result.return_pct, Decimal)
        assert isinstance(result.win_rate, Decimal)
        assert result.max_drawdown_dollars >= Decimal("0")

        # Print-ish summary (pytest -s shows this)
        print()
        print("=== END-TO-END BACKTEST RESULT ===")
        print(f"symbol:            {result.symbol}")
        print(f"bars_processed:    {result.bars_processed}")
        print(f"signals_emitted:   {result.signals_emitted}")
        print(f"entries:           {result.entries}")
        print(f"closed_trades:     {result.closed_trades}")
        print(f"vetoes:            {result.vetoes}")
        print(f"starting_equity:   {result.starting_equity}")
        print(f"ending_equity:     {result.ending_equity}")
        print(f"peak_equity:       {result.peak_equity}")
        print(f"min_equity:        {result.min_equity}")
        print(f"realised_pnl:      {result.realised_pnl}")
        print(f"max_drawdown_$:    {result.max_drawdown_dollars}")
        print(f"return_pct:        {result.return_pct:.4%}")
        print(f"win_rate:          {result.win_rate:.2%}")
        print(f"audit_events:      {result.audit_events}")
        print(f"tdd_floor_final:   {final_snap.current_floor}")
        print(f"tdd_peak_final:    {final_snap.peak_equity}")
