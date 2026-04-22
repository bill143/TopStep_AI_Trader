# 03 — Paper trading

**Status:** paper **backtest** ready today via `execution/paper/simulator.py`.
Paper **forward-test** on a live feed lands in **Step 3** once Tradovate and
Rithmic adapters exist.

## What ships in Step 2

`BrokerSimulator` - deterministic backtest broker:
- Submits market entries with attached SL + TP in ticks.
- Evaluates SL/TP per bar given high/low.
- Applies configurable slippage (default 1 tick) and commission
  ($1.50 / contract round-trip by default).
- Emits `Fill` events on every fill (entry, SL, TP, manual exit).

## Paper forward-test (Step 3)

The Step-3 forward-test loop:
1. Subscribe to a live Tradovate WS feed (Step 3 module
   `data/feeds/tradovate_feed.py`).
2. Reuse the same `Strategy` class you backtest with.
3. Swap `BrokerSimulator` for a `PaperBroker` that talks to a broker's
   simulated account (no real-money route).
4. Monitor via the RPC controller (`/status`, `/profit`, `/tdd`).
5. Any rule breach auto-trips the kill-switch.

Paper must pass the same test vector the e2e backtest passes before the
adapter is promoted to live.
