# CLEAN-ROOM IMPLEMENTATION
# Step 4B-2 - Broker adapter base interfaces
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Broker adapter contract layer.

Provides granular abstract bases that decompose the monolithic BrokerAdapter
into focused responsibilities. Concrete adapters (4B-3) implement these
individually; PaperBroker conforms as the reference implementation.

Interface hierarchy:
    BrokerAdapter (legacy, Step 4A)
    └── composed of:
        ├── OrderMapper      — translates OrderIntent ↔ broker-native format
        ├── QuoteStream      — real-time market data subscription
        ├── PositionTracker  — position reconciliation loop
        └── FillConsumer     — processes fill/execution reports
"""

from app.broker_adapters.interfaces import (
    BrokerAdapterV2,
    FillConsumer,
    FillReport,
    OrderMapper,
    PositionTracker,
    QuoteStream,
)

__all__ = [
    "BrokerAdapterV2",
    "FillConsumer",
    "FillReport",
    "OrderMapper",
    "PositionTracker",
    "QuoteStream",
]
