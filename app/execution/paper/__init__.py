"""Paper broker — default adapter.

Simulates realistic fills with configurable slippage, per-symbol commissions,
and fill latency. Uses the DB positions/orders tables as its state store so
the UI sees the same picture a live broker would show.
"""

from app.execution.paper.paper_broker import PaperBroker, PaperBrokerConfig

__all__ = ["PaperBroker", "PaperBrokerConfig"]
