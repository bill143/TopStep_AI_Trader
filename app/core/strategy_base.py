# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §B; Jesse Strategy hooks + Freqtrade veto hooks
# Source repos NOT copied. Jesse/Freqtrade hook shapes documented in 10/12 reports
# and reimplemented clean-room here.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Polymorphic StrategyBase.

Hook surface (what a user overrides):

  * ``on_candle(ctx)``                - every new bar
  * ``should_long(ctx)``              - entry gate for long
  * ``should_short(ctx)``              - entry gate for short
  * ``stop_loss_ticks(ctx)``           - distance from entry, in ticks
  * ``take_profit_ticks(ctx)``         - distance from entry, in ticks
  * ``confirm_entry(ctx, signal)``     - last-mile entry veto (Freqtrade-style)
  * ``confirm_exit(ctx, signal)``      - last-mile exit veto
  * ``on_open_position(ctx, fill)``    - post-fill hook
  * ``on_close_position(ctx, fill)``   - post-close hook
  * ``on_stop_loss(ctx, fill)``        - SL-specific hook
  * ``on_take_profit(ctx, fill)``      - TP-specific hook

All hooks receive a ``StrategyContext`` holding the current candle, active
position snapshot, indicator cache, and the risk snapshot. Strategies never
import the broker, the risk engine, or the execution router directly - they
emit ``Signal`` objects and the engine wires downstream.
"""

from __future__ import annotations

import logging
from abc import ABC
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any

from data.feeds.stale_bar_guard import Bar

log = logging.getLogger(__name__)


class SignalType(str, Enum):
    ENTER_LONG = "enter_long"
    ENTER_SHORT = "enter_short"
    EXIT = "exit"
    HOLD = "hold"


@dataclass(frozen=True)
class Signal:
    """One strategy-emitted intent. ``None`` ticks/stops for HOLD."""

    type: SignalType
    symbol: str
    stop_ticks: int | None = None
    take_profit_ticks: int | None = None
    confidence: Decimal = Decimal("1")
    strategy_id: str = ""
    reason: str = ""


@dataclass
class StrategyContext:
    """Read-only snapshot handed to strategy hooks on each candle."""

    bar: Bar
    symbol: str
    timeframe_minutes: int
    indicator_cache: dict[str, Any] = field(default_factory=dict)
    open_position_qty: int = 0
    open_position_avg_price: Decimal | None = None
    equity: Decimal = Decimal("0")
    extras: dict[str, Any] = field(default_factory=dict)


class StrategyBase(ABC):
    """Override the hooks your strategy needs. Defaults are safe no-ops.

    Concrete subclasses MUST set ``strategy_id`` (string, unique per run).
    """

    strategy_id: str = "unnamed"

    def __init__(self, strategy_id: str | None = None) -> None:
        if strategy_id is not None:
            self.strategy_id = strategy_id

    # --- user-overridable hooks -----------------------------------------
    def on_candle(self, ctx: StrategyContext) -> Signal:
        """Evaluate one bar; return a Signal. Default = HOLD."""
        return Signal(type=SignalType.HOLD, symbol=ctx.symbol, strategy_id=self.strategy_id)

    def should_long(self, ctx: StrategyContext) -> bool:
        return False

    def should_short(self, ctx: StrategyContext) -> bool:
        return False

    def stop_loss_ticks(self, ctx: StrategyContext) -> int:
        """Default SL distance: 8 ticks - conservative. Override per strategy."""
        return 8

    def take_profit_ticks(self, ctx: StrategyContext) -> int:
        """Default TP distance: 16 ticks (1:2 R:R). Override per strategy."""
        return 16

    # --- last-mile vetoes (Freqtrade-style) -----------------------------
    def confirm_entry(self, ctx: StrategyContext, signal: Signal) -> bool:
        return True

    def confirm_exit(self, ctx: StrategyContext, signal: Signal) -> bool:
        return True

    # --- post-fill hooks -------------------------------------------------
    def on_open_position(self, ctx: StrategyContext, fill_price: Decimal, qty: int) -> None: ...
    def on_close_position(self, ctx: StrategyContext, fill_price: Decimal, pnl: Decimal) -> None: ...
    def on_stop_loss(self, ctx: StrategyContext, fill_price: Decimal, pnl: Decimal) -> None: ...
    def on_take_profit(self, ctx: StrategyContext, fill_price: Decimal, pnl: Decimal) -> None: ...


class ComposedStrategy(StrategyBase):
    """Convenience: compose on_candle() from should_long / should_short defaults.

    Useful for simple strategies that only need directional gates.
    """

    def on_candle(self, ctx: StrategyContext) -> Signal:
        if ctx.open_position_qty > 0:
            # Long open; exit on short signal
            if self.should_short(ctx):
                return Signal(type=SignalType.EXIT, symbol=ctx.symbol, strategy_id=self.strategy_id,
                              reason="should_short while long")
            return Signal(type=SignalType.HOLD, symbol=ctx.symbol, strategy_id=self.strategy_id)
        if ctx.open_position_qty < 0:
            if self.should_long(ctx):
                return Signal(type=SignalType.EXIT, symbol=ctx.symbol, strategy_id=self.strategy_id,
                              reason="should_long while short")
            return Signal(type=SignalType.HOLD, symbol=ctx.symbol, strategy_id=self.strategy_id)

        # Flat: consider entries
        if self.should_long(ctx):
            return Signal(
                type=SignalType.ENTER_LONG,
                symbol=ctx.symbol,
                stop_ticks=self.stop_loss_ticks(ctx),
                take_profit_ticks=self.take_profit_ticks(ctx),
                strategy_id=self.strategy_id,
            )
        if self.should_short(ctx):
            return Signal(
                type=SignalType.ENTER_SHORT,
                symbol=ctx.symbol,
                stop_ticks=self.stop_loss_ticks(ctx),
                take_profit_ticks=self.take_profit_ticks(ctx),
                strategy_id=self.strategy_id,
            )
        return Signal(type=SignalType.HOLD, symbol=ctx.symbol, strategy_id=self.strategy_id)
