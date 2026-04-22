# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §E - paper broker simulator (backtest mode)
# Source repos NOT copied. Clean-room design; Backtrader / Jesse compared as
# patterns but no code read.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Deterministic backtest broker.

Responsibilities
----------------
* Accept market orders with attached stop-loss + take-profit in ticks.
* On each subsequent bar, evaluate whether SL or TP would fill given the bar's
  high/low. Fills happen at the stop or limit price (no better), not mid-bar.
* Account for commission and per-tick slippage.
* Emit ``Fill`` events on any fill (entry, SL, TP, manual exit).
* Track realised P&L.

**Deterministic ordering** for SL/TP evaluation when both trigger in the same
bar: SL wins (conservative). Operators can flip via ``SimConfig.sl_first=False``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Callable

from data.feeds.stale_bar_guard import Bar
from data.instruments.instrument_catalog import Instrument

log = logging.getLogger(__name__)


class FillKind(str, Enum):
    ENTRY = "entry"
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"
    MANUAL_EXIT = "manual_exit"


@dataclass(frozen=True)
class Fill:
    symbol: str
    kind: FillKind
    qty: int  # positive = long add / short close; negative = short open / long close
    price: Decimal
    at: datetime
    pnl: Decimal = Decimal("0")


@dataclass
class OpenOrder:
    symbol: str
    direction: str  # "long" or "short"
    qty: int
    entry_price: Decimal
    stop_price: Decimal
    take_profit_price: Decimal
    strategy_id: str = ""
    opened_at: datetime | None = None


@dataclass
class SimConfig:
    """Knobs for broker sim behaviour."""

    commission_per_contract: Decimal = Decimal("1.50")  # round-trip
    slippage_ticks: int = 1  # worst-case
    sl_first: bool = True  # when SL and TP both trigger in one bar, SL wins


class BrokerSimulator:
    """Paper-broker simulator used inside BacktestEngine.

    Usage
    -----
    >>> sim = BrokerSimulator(instrument=mes_spec, starting_equity=Decimal("50000"))
    >>> sim.submit_entry("MES", direction="long", qty=1, entry_price=Decimal("5000"),
    ...                  stop_ticks=8, tp_ticks=16, strategy_id="mom-v1",
    ...                  at=bar.timestamp)
    >>> fills = sim.on_bar(bar)  # maybe SL/TP fires
    """

    def __init__(
        self,
        instrument: Instrument,
        starting_equity: Decimal,
        config: SimConfig | None = None,
        on_fill: Callable[[Fill], None] | None = None,
    ) -> None:
        if starting_equity <= Decimal("0"):
            raise ValueError("starting_equity must be > 0")
        self._instrument = instrument
        self._equity = starting_equity
        self._config = config or SimConfig()
        self._on_fill = on_fill
        self._open: OpenOrder | None = None
        self._realised_pnl = Decimal("0")
        self._closed_trades: list[Fill] = []
        self._all_fills: list[Fill] = []

    # --- properties -----------------------------------------------------
    @property
    def equity(self) -> Decimal:
        return self._equity

    @property
    def realised_pnl(self) -> Decimal:
        return self._realised_pnl

    @property
    def open_order(self) -> OpenOrder | None:
        return self._open

    @property
    def open_qty(self) -> int:
        return 0 if self._open is None else self._open.qty

    @property
    def closed_trade_count(self) -> int:
        return len(self._closed_trades)

    @property
    def closed_trades(self) -> list[Fill]:
        return list(self._closed_trades)

    @property
    def all_fills(self) -> list[Fill]:
        return list(self._all_fills)

    # --- entry ----------------------------------------------------------
    def submit_entry(
        self,
        symbol: str,
        direction: str,
        qty: int,
        entry_price: Decimal,
        stop_ticks: int,
        tp_ticks: int,
        at: datetime,
        strategy_id: str = "",
    ) -> Fill:
        """Submit a market entry with attached SL + TP."""
        if self._open is not None:
            raise RuntimeError("BrokerSimulator supports only one open position at a time")
        if qty <= 0:
            raise ValueError(f"qty must be > 0, got {qty}")
        if direction not in ("long", "short"):
            raise ValueError(f"direction must be 'long' or 'short', got {direction!r}")
        if symbol != self._instrument.symbol:
            raise ValueError(
                f"symbol mismatch: instrument is {self._instrument.symbol!r}, order is {symbol!r}"
            )

        tick = self._instrument.tick_size
        slip = Decimal(self._config.slippage_ticks) * tick
        # Worst-case slippage on entry (pay the spread going in)
        fill_price = entry_price + slip if direction == "long" else entry_price - slip

        if direction == "long":
            stop_price = fill_price - Decimal(stop_ticks) * tick
            tp_price = fill_price + Decimal(tp_ticks) * tick
        else:
            stop_price = fill_price + Decimal(stop_ticks) * tick
            tp_price = fill_price - Decimal(tp_ticks) * tick

        self._open = OpenOrder(
            symbol=symbol,
            direction=direction,
            qty=qty,
            entry_price=fill_price,
            stop_price=stop_price,
            take_profit_price=tp_price,
            strategy_id=strategy_id,
            opened_at=at,
        )
        fill = Fill(symbol=symbol, kind=FillKind.ENTRY, qty=qty if direction == "long" else -qty,
                    price=fill_price, at=at)
        self._all_fills.append(fill)
        if self._on_fill is not None:
            self._on_fill(fill)
        return fill

    # --- bar-driven evaluation -----------------------------------------
    def on_bar(self, bar: Bar) -> list[Fill]:
        """Evaluate whether SL or TP triggers on this bar. Returns any fills."""
        if self._open is None:
            return []
        fills: list[Fill] = []
        o = self._open

        if o.direction == "long":
            sl_hit = bar.low <= o.stop_price
            tp_hit = bar.high >= o.take_profit_price
        else:
            sl_hit = bar.high >= o.stop_price
            tp_hit = bar.low <= o.take_profit_price

        if sl_hit and tp_hit:
            if self._config.sl_first:
                fills.append(self._close_at(o.stop_price, FillKind.STOP_LOSS, bar.timestamp))
            else:
                fills.append(self._close_at(o.take_profit_price, FillKind.TAKE_PROFIT, bar.timestamp))
        elif sl_hit:
            fills.append(self._close_at(o.stop_price, FillKind.STOP_LOSS, bar.timestamp))
        elif tp_hit:
            fills.append(self._close_at(o.take_profit_price, FillKind.TAKE_PROFIT, bar.timestamp))

        return fills

    def manual_exit(self, at_price: Decimal, at: datetime) -> Fill:
        """Close at an externally-chosen price (e.g. strategy-triggered exit)."""
        if self._open is None:
            raise RuntimeError("no open position to exit")
        return self._close_at(at_price, FillKind.MANUAL_EXIT, at)

    def _close_at(self, price: Decimal, kind: FillKind, at: datetime) -> Fill:
        assert self._open is not None
        o = self._open
        # P&L per contract in ticks:
        if o.direction == "long":
            tick_diff = (price - o.entry_price) / self._instrument.tick_size
        else:
            tick_diff = (o.entry_price - price) / self._instrument.tick_size
        gross = tick_diff * self._instrument.tick_value * Decimal(o.qty)
        commission = self._config.commission_per_contract * Decimal(o.qty)
        pnl = gross - commission
        self._realised_pnl += pnl
        self._equity += pnl
        fill = Fill(
            symbol=o.symbol, kind=kind,
            qty=-o.qty if o.direction == "long" else o.qty,
            price=price, at=at, pnl=pnl,
        )
        self._open = None
        self._all_fills.append(fill)
        self._closed_trades.append(fill)
        if self._on_fill is not None:
            self._on_fill(fill)
        return fill
