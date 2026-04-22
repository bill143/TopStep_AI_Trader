# Broker Adapter Interfaces

## Architecture

The broker adapter layer decomposes broker integration into five focused interfaces:

```
BrokerAdapterV2 (composed)
├── OrderMapper      — OrderIntent ↔ broker-native format translation
├── QuoteStream      — real-time market data subscription + auto-reconnect
├── PositionTracker  — position snapshot, delta, and reconciliation
└── FillConsumer     — fill/execution report processing + callbacks
```

## Interface Contract

### OrderMapper

```python
class OrderMapper(ABC):
    def to_native(self, intent: OrderIntent, *, client_id: str) -> dict[str, Any]
    def from_native_ack(self, raw: dict[str, Any], *, client_id: str) -> BrokerOrderAck
    def resolve_symbol(self, canonical_symbol: str) -> str
```

**When implementing:** Map canonical symbols (ES, NQ, MES) to broker-specific format
(e.g., Tradovate uses `ESZ4` for front-month). Handle bracket orders (stop + TP) in
`to_native` — the broker's API may require them as separate linked orders.

### QuoteStream

```python
class QuoteStream(ABC):
    async def connect(self) -> None
    async def subscribe(self, symbols: list[str], callback: QuoteCallback) -> None
    async def unsubscribe(self, symbols: list[str]) -> None
    async def disconnect(self) -> None
    def is_connected(self) -> bool
```

**When implementing:** Use the broker's WebSocket feed. Implement auto-reconnect with
exponential backoff. Normalize all quotes to our `Quote(symbol, bid, ask, last, ts)`
dataclass. Buffer quotes during reconnection — don't drop them.

### PositionTracker

```python
class PositionTracker(ABC):
    async def get_positions(self) -> list[BrokerPosition]
    async def get_position(self, symbol: str) -> BrokerPosition | None
    async def reconcile(self, our_positions: list[BrokerPosition]) -> list[PositionDiscrepancy]
```

**When implementing:** Poll every 5-10s or subscribe to position updates. `reconcile()`
compares our DB state with the broker's — any discrepancy should trigger an alert via
the notification service. This is critical for TopStep compliance.

### FillConsumer

```python
class FillConsumer(ABC):
    async def start(self, callback: FillCallback) -> None
    async def stop(self) -> None
```

**When implementing:** Subscribe to the broker's execution report stream. Each fill must
be normalized to `FillReport(broker_order_id, symbol, qty, price, commission, fill_time,
is_partial, remaining_qty)`. Partial fills require careful handling — don't close the
position tracker entry until `remaining_qty == 0`.

### BrokerAdapterV2

The composed interface. Concrete adapters implement this and expose sub-interfaces as
properties. The order router depends on this single type.

## Reference Implementation

`PaperBrokerV2` in `paper_adapter.py` wraps the existing `PaperBroker` and implements
all interfaces. Use this as the template for Tradovate/Rithmic/NinjaTrader in Step 4B-3.

## Adding a New Broker (4B-3 checklist)

1. Create `app/broker_adapters/{broker_name}/` directory
2. Implement `OrderMapper` — handle symbol mapping + order format
3. Implement `QuoteStream` — WebSocket connection + auto-reconnect
4. Implement `PositionTracker` — REST polling or WebSocket subscription
5. Implement `FillConsumer` — execution report stream
6. Compose into `{BrokerName}AdapterV2(BrokerAdapterV2)`
7. Register in the adapter factory (TBD in 4B-3)
8. Add integration tests against the broker's sandbox environment
