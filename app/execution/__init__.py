"""Async execution layer.

The ``BrokerAdapter`` ABC in ``broker_interface`` defines the contract every
broker implementation satisfies: paper simulator, Tradovate (Step 4B),
Rithmic (Step 4B), NinjaTrader bridge (Step 4B).

Paper is the default adapter. Live adapters are opt-in and gated by the
``LiveModeController``.
"""
