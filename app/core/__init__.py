"""Core engine, event bus, scheduler, strategy base, pre-trade simulator."""

from app.core.engine import BacktestEngine, EngineResult
from app.core.event_bus import Event, EventBus, EventType
from app.core.pre_trade_simulator import (
    PreTradeSimulator,
    PreTradeVerdict,
    TradeProposal,
)
from app.core.strategy_base import Signal, SignalType, StrategyBase, StrategyContext

__all__ = [
    "BacktestEngine",
    "EngineResult",
    "Event",
    "EventBus",
    "EventType",
    "PreTradeSimulator",
    "PreTradeVerdict",
    "Signal",
    "SignalType",
    "StrategyBase",
    "StrategyContext",
    "TradeProposal",
]
