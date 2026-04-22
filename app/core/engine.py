# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §A - unified engine (backtest mode this session,
# live in Step 3)
# Source repos NOT copied. Inspired only by the public "one Strategy, two
# drivers" idea from Jesse's docs and Cerebro's event-loop description.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Event-driven backtest engine (minimal but complete).

Responsibilities
----------------
* Iterate a bar stream for one symbol + timeframe.
* On each bar:
  1. Update indicators (strategies may cache their own; the engine stays thin).
  2. Tick the broker sim to apply any SL/TP fills.
  3. Ask strategy for a Signal.
  4. If signal is ENTER_LONG/ENTER_SHORT: run pre-trade simulator;
     on approval, size through the phase sizer, submit to the broker sim.
  5. If signal is EXIT: manually exit the broker sim.
  6. Publish events on the bus and write the audit log.
* Return a rich ``EngineResult`` with metrics when the stream ends.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Iterable

from app.core.event_bus import Event, EventBus, EventType
from app.core.pre_trade_simulator import (
    PreTradeSimulator,
    PreTradeVerdict,
    TradeProposal,
)
from app.core.strategy_base import Signal, SignalType, StrategyBase, StrategyContext
from compliance.topstep_audit_log import AuditEventKind, TopStepAuditLog
from data.feeds.stale_bar_guard import Bar
from data.instruments.instrument_catalog import Instrument
from execution.paper.simulator import BrokerSimulator, Fill, FillKind
from risk.kill_switch.unified_kill_switch import UnifiedKillSwitch
from risk.position_sizing.phase_aware_sizer import (
    PhaseAwareSizer,
    SizeRequest,
)
from risk.topstep_rules.trailing_drawdown_ledger import TrailingDrawdownLedger

log = logging.getLogger(__name__)


@dataclass
class EngineResult:
    symbol: str
    bars_processed: int
    signals_emitted: int
    vetoes: int
    entries: int
    fills: list[Fill]
    starting_equity: Decimal
    ending_equity: Decimal
    peak_equity: Decimal
    min_equity: Decimal
    realised_pnl: Decimal
    max_drawdown_dollars: Decimal
    audit_events: int
    closed_trades: int

    @property
    def return_pct(self) -> Decimal:
        if self.starting_equity == Decimal("0"):
            return Decimal("0")
        return (self.ending_equity - self.starting_equity) / self.starting_equity

    @property
    def win_rate(self) -> Decimal:
        wins = sum(1 for f in self.fills if f.kind == FillKind.TAKE_PROFIT)
        losses = sum(1 for f in self.fills if f.kind == FillKind.STOP_LOSS)
        if wins + losses == 0:
            return Decimal("0")
        return Decimal(wins) / Decimal(wins + losses)


@dataclass
class BacktestEngine:
    """Runs a single-symbol single-TF backtest end to end.

    The components (sim, sizer, TDD, MLL, consistency, kill-switch,
    pre-trade simulator) are injected - the engine only orchestrates.
    """

    instrument: Instrument
    strategy: StrategyBase
    broker: BrokerSimulator
    sizer: PhaseAwareSizer
    pre_trade: PreTradeSimulator
    tdd_ledger: TrailingDrawdownLedger
    kill_switch: UnifiedKillSwitch
    audit_log: TopStepAuditLog
    event_bus: EventBus = field(default_factory=EventBus)

    def run(self, bars: Iterable[Bar]) -> EngineResult:
        """Iterate ``bars``, drive the full stack, return an ``EngineResult``."""
        starting_equity = self.broker.equity
        peak = starting_equity
        trough = starting_equity
        max_dd = Decimal("0")
        signals = 0
        vetoes = 0
        entries = 0

        self.audit_log.record(
            AuditEventKind.ENGINE_START,
            {"symbol": self.instrument.symbol, "starting_equity": starting_equity},
        )
        self.event_bus.publish(Event(type=EventType.ENGINE_START,
                                     payload={"symbol": self.instrument.symbol}))

        bars_processed = 0
        for bar in bars:
            bars_processed += 1

            # --- 1. tick the broker with the bar -------------------------
            bar_fills = self.broker.on_bar(bar)
            for fill in bar_fills:
                self._publish_fill(fill)
                self._after_fill(fill, bar)

            # --- 2. equity tracking (peak + drawdown) --------------------
            eq = self.broker.equity
            self.tdd_ledger.update_equity(eq)
            if eq > peak:
                peak = eq
            if eq < trough:
                trough = eq
            dd = peak - eq
            if dd > max_dd:
                max_dd = dd

            # --- 3. kill-switch gate -------------------------------------
            if self.kill_switch.orders_blocked:
                continue

            # --- 4. evaluate strategy ------------------------------------
            ctx = StrategyContext(
                bar=bar,
                symbol=self.instrument.symbol,
                timeframe_minutes=bar.timeframe_minutes,
                open_position_qty=self.broker.open_qty,
                open_position_avg_price=(self.broker.open_order.entry_price
                                         if self.broker.open_order else None),
                equity=eq,
            )
            signal = self.strategy.on_candle(ctx)
            signals += 1
            self.event_bus.publish(Event(type=EventType.SIGNAL, payload=signal,
                                         source=self.strategy.strategy_id))

            if signal.type is SignalType.HOLD:
                continue

            if signal.type is SignalType.EXIT and self.broker.open_order is not None:
                if self.strategy.confirm_exit(ctx, signal):
                    fill = self.broker.manual_exit(bar.close, bar.timestamp)
                    self._publish_fill(fill)
                    self._after_fill(fill, bar)
                continue

            # Entry path (LONG / SHORT)
            if signal.type in (SignalType.ENTER_LONG, SignalType.ENTER_SHORT):
                if self.broker.open_order is not None:
                    # Already in a position - skip double-entry
                    continue
                if signal.stop_ticks is None or signal.take_profit_ticks is None:
                    vetoes += 1
                    self.audit_log.record(
                        AuditEventKind.RISK_VETO,
                        {"reason": "missing stop_ticks or tp_ticks", "signal": signal.type.value},
                    )
                    continue

                direction = "long" if signal.type is SignalType.ENTER_LONG else "short"

                # Size the trade (phase sizer)
                sz = self.sizer.size(SizeRequest(
                    symbol=self.instrument.symbol,
                    persona_risk_per_trade=Decimal("200"),  # baseline; real use pulls from persona
                    stop_ticks=Decimal(signal.stop_ticks),
                    tick_value=self.instrument.tick_value,
                ))
                if sz.contracts <= 0:
                    vetoes += 1
                    self.audit_log.record(
                        AuditEventKind.RISK_VETO,
                        {"reason": f"sizer {sz.reason}"},
                    )
                    continue

                proposal = TradeProposal(
                    symbol=self.instrument.symbol,
                    direction=direction,
                    contracts=sz.contracts,
                    entry_price=bar.close,
                    stop_ticks=signal.stop_ticks,
                    strategy_id=self.strategy.strategy_id,
                )
                verdict: PreTradeVerdict = self.pre_trade.check(proposal, eq)
                self.event_bus.publish(Event(type=EventType.PRE_TRADE_VERDICT, payload=verdict))

                if not verdict.approved:
                    vetoes += 1
                    self.audit_log.record(
                        AuditEventKind.RISK_VETO,
                        {
                            "reason": verdict.as_reason(),
                            "projected_equity_on_stop": verdict.projected_equity_on_stop,
                            "risk_dollars": verdict.projected_risk_dollars,
                        },
                    )
                    continue

                if not self.strategy.confirm_entry(ctx, signal):
                    vetoes += 1
                    self.audit_log.record(
                        AuditEventKind.RISK_VETO,
                        {"reason": "strategy confirm_entry returned False"},
                    )
                    continue

                fill = self.broker.submit_entry(
                    symbol=self.instrument.symbol,
                    direction=direction,
                    qty=sz.contracts,
                    entry_price=bar.close,
                    stop_ticks=signal.stop_ticks,
                    tp_ticks=signal.take_profit_ticks,
                    at=bar.timestamp,
                    strategy_id=self.strategy.strategy_id,
                )
                entries += 1
                self.audit_log.record(
                    AuditEventKind.PRE_TRADE_APPROVAL,
                    {
                        "direction": direction,
                        "qty": sz.contracts,
                        "entry_price": fill.price,
                        "stop_ticks": signal.stop_ticks,
                        "tp_ticks": signal.take_profit_ticks,
                    },
                )
                self._publish_fill(fill)

        self.audit_log.record(
            AuditEventKind.ENGINE_STOP,
            {
                "bars_processed": bars_processed,
                "entries": entries,
                "vetoes": vetoes,
                "ending_equity": self.broker.equity,
            },
        )
        self.event_bus.publish(Event(type=EventType.ENGINE_STOP,
                                     payload={"bars_processed": bars_processed}))

        return EngineResult(
            symbol=self.instrument.symbol,
            bars_processed=bars_processed,
            signals_emitted=signals,
            vetoes=vetoes,
            entries=entries,
            fills=self.broker.all_fills,
            starting_equity=starting_equity,
            ending_equity=self.broker.equity,
            peak_equity=peak,
            min_equity=trough,
            realised_pnl=self.broker.realised_pnl,
            max_drawdown_dollars=max_dd,
            audit_events=self.audit_log.count(),
            closed_trades=self.broker.closed_trade_count,
        )

    # --- internals -----------------------------------------------------
    def _publish_fill(self, fill: Fill) -> None:
        self.event_bus.publish(Event(type=EventType.ORDER_FILLED, payload=fill))
        self.audit_log.record(
            AuditEventKind.ORDER_FILLED,
            {
                "symbol": fill.symbol, "kind": fill.kind.value, "qty": fill.qty,
                "price": fill.price, "at": fill.at, "pnl": fill.pnl,
            },
        )

    def _after_fill(self, fill: Fill, bar: Bar) -> None:
        # Feed realised P&L into kill-switch for consecutive-losses tracking.
        if fill.kind in (FillKind.STOP_LOSS, FillKind.TAKE_PROFIT, FillKind.MANUAL_EXIT):
            self.kill_switch.record_trade_result(fill.pnl)
