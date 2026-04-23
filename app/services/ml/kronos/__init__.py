"""Kronos K-line forecasting integration.

Wraps the NeoQuasar/Kronos foundation model for candlestick prediction
with caching, evaluation, and agent-context formatting.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

# Module-level registry so agent nodes can access the client singleton
# without coupling to FastAPI app.state.
_client_registry: dict[str, Any] = {}
