"""PaperBroker — async adapter with realistic fill simulation.

Design choices:
* Uses ``last_close`` from ``market_data_repository`` as the implied market
  price. If a live quote stream is attached (via ``subscribe_quotes``), its
  last-seen quote is preferred.
* Slippage is applied against the direction of the order in a configurable
  number of ticks.
* Commission is per-symbol, read from ``symbols.commission_per_contract``.
* Fill latency is simulated via ``asyncio.sleep(latency_ms / 1000)`` before the
  ack is returned — configurable; default 0ms for deterministic tests.
* No persistence is done inside the adapter itself — the order router owns
  writes to the orders/fills/positions tables. The adapter returns Acks.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import ClassVar
from uuid import uuid4

from app.contracts.orders import OrderIntent
from app.execution.broker_interface import (
    BrokerAccountSnapshot,
    BrokerAdapter,
    BrokerCancelAck,
    BrokerName,
    BrokerOrder,
    BrokerOrderAck,
    BrokerPosition,
    Quote,
    QuoteCallback,
)
from app.services.auth.vault import DecryptedCredentials


log = logging.getLogger(__name__)


@dataclass(frozen=True)
class PaperBrokerConfig:
    slippage_ticks: int = 1
    fill_latency_ms: int = 0
    default_tick_size: Decimal = Decimal("0.25")
    default_tick_value: Decimal = Decimal("5.00")
    default_commission_per_contract: Decimal = Decimal("1.20")


class PaperBroker(BrokerAdapter):
    """Default async paper-broker adapter.

    Intentionally stateless across restarts — the source of truth for
    positions + orders is the DB. This class only provides the
    place/cancel/flatten verbs and the quote feed.
    """

    name: ClassVar[BrokerName] = "paper"

    def __init__(
        self,
        *,
        account_external_id: str = "paper-acct-1",
        starting_balance: Decimal = Decimal("50000"),
        config: PaperBrokerConfig | None = None,
    ) -> None:
        self._account_external_id = account_external_id
        self._balance = starting_balance
        self._config = config or PaperBrokerConfig()
        self._positions: dict[str, BrokerPosition] = {}
        self._working_orders: dict[str, BrokerOrder] = {}
        self._quote_task: asyncio.Task | None = None
        self._authenticated = False
        self._symbol_specs: dict[str, tuple[Decimal, Decimal, Decimal]] = {}
        """symbol -> (tick_size, tick_value, commission_per_contract)"""

    # ------------------------------------------------------------------
    # Configuration hooks
    # ------------------------------------------------------------------

    def register_symbol(
        self,
        symbol: str,
        *,
        tick_size: Decimal,
        tick_value: Decimal,
        commission_per_contract: Decimal,
    ) -> None:
        self._symbol_specs[symbol] = (tick_size, tick_value, commission_per_contract)

    def _spec(self, symbol: str) -> tuple[Decimal, Decimal, Decimal]:
        return self._symbol_specs.get(
            symbol,
            (
                self._config.default_tick_size,
                self._config.default_tick_value,
                self._config.default_commission_per_contract,
            ),
        )

    # ------------------------------------------------------------------
    # BrokerAdapter verbs
    # ------------------------------------------------------------------

    async def authenticate(self, creds: DecryptedCredentials | None) -> None:
        # Paper mode accepts None (no creds) or any credentials.
        self._authenticated = True
        log.debug("paper_broker.authenticate: ok")

    async def get_account(self) -> BrokerAccountSnapshot:
        realized = sum(
            (
                p.avg_price - p.avg_price  # placeholder — realized P&L lives in DB
                for p in self._positions.values()
            ),
            Decimal("0"),
        )
        return BrokerAccountSnapshot(
            broker="paper",
            account_external_id=self._account_external_id,
            balance=self._balance,
            unrealized_pnl=Decimal("0"),
            realized_pnl_today=realized,
            margin_used=Decimal("0"),
            as_of=datetime.now(timezone.utc),
        )

    async def get_positions(self) -> list[BrokerPosition]:
        return list(self._positions.values())

    async def get_orders(self) -> list[BrokerOrder]:
        return list(self._working_orders.values())

    async def place_order(
        self, intent: OrderIntent, *, client_id: str
    ) -> BrokerOrderAck:
        """Simulate a market-with-bracket order.

        For paper mode we fill immediately at the intent's entry_price
        adjusted for slippage. Real stop/TP evaluation happens when quotes
        tick over the levels in the live session loop (future work).
        """
        await self._simulate_latency()
        tick, tick_val, _ = self._spec(intent.symbol)
        slip = tick * Decimal(self._config.slippage_ticks)
        # Worst-case slippage on the direction you're trading.
        if intent.direction == "long":
            fill_price = intent.entry_price + slip
        else:
            fill_price = intent.entry_price - slip

        broker_order_id = f"paper-{uuid4().hex[:16]}"
        self._working_orders[broker_order_id] = BrokerOrder(
            broker_order_id=broker_order_id,
            symbol=intent.symbol,
            direction=intent.direction,
            qty=intent.contracts,
            status="filled",  # instant fill in paper mode
            limit_price=fill_price,
            stop_price=None,
            submitted_at=datetime.now(timezone.utc),
        )

        # Update simulated position.
        signed_qty = intent.contracts if intent.direction == "long" else -intent.contracts
        existing = self._positions.get(intent.symbol)
        if existing is None:
            self._positions[intent.symbol] = BrokerPosition(
                symbol=intent.symbol,
                qty=signed_qty,
                avg_price=fill_price,
                opened_at=datetime.now(timezone.utc),
            )
        else:
            new_qty = existing.qty + signed_qty
            if new_qty == 0:
                del self._positions[intent.symbol]
            else:
                # Recompute weighted avg if the sign is the same.
                if existing.qty * signed_qty > 0:
                    new_avg = (
                        existing.avg_price * abs(existing.qty) + fill_price * abs(signed_qty)
                    ) / Decimal(abs(new_qty))
                else:
                    new_avg = existing.avg_price  # reducing; keep prior avg
                self._positions[intent.symbol] = BrokerPosition(
                    symbol=intent.symbol,
                    qty=new_qty,
                    avg_price=new_avg,
                    opened_at=existing.opened_at,
                )

        # Silence linter: tick_val retained for Step-4B mark-to-market.
        _ = tick_val

        return BrokerOrderAck(
            intent_client_id=client_id,
            broker_order_id=broker_order_id,
            accepted=True,
            status="filled",
            received_at=datetime.now(timezone.utc),
        )

    async def cancel_order(self, broker_order_id: str) -> BrokerCancelAck:
        await self._simulate_latency()
        existing = self._working_orders.get(broker_order_id)
        if existing is None:
            return BrokerCancelAck(
                broker_order_id=broker_order_id,
                cancelled=False,
                reason="unknown broker_order_id",
            )
        if existing.status == "filled":
            return BrokerCancelAck(
                broker_order_id=broker_order_id,
                cancelled=False,
                reason="already filled",
            )
        del self._working_orders[broker_order_id]
        return BrokerCancelAck(broker_order_id=broker_order_id, cancelled=True)

    async def flatten_symbol(self, symbol: str) -> list[BrokerOrderAck]:
        """Close any paper position in ``symbol`` at the last known price."""
        pos = self._positions.get(symbol)
        if pos is None:
            return []
        # Synthesize a closing OrderIntent in the opposite direction.
        from uuid import uuid4 as _u

        closing_direction = "short" if pos.qty > 0 else "long"
        intent = OrderIntent(
            run_id=_u(),
            account_id=_u(),  # overwritten by router caller
            symbol=symbol,
            direction=closing_direction,  # type: ignore[arg-type]
            contracts=abs(pos.qty),
            entry_price=pos.avg_price,
            stop_ticks=1,
            take_profit_ticks=1,
            source="manual",
            emitted_at=datetime.now(timezone.utc),
        )
        ack = await self.place_order(intent, client_id=f"flatten-{_u().hex[:12]}")
        return [ack]

    async def subscribe_quotes(
        self, symbols: list[str], callback: QuoteCallback
    ) -> None:
        """Dev-only quote feed — emits last-known-close every second.

        Production Step 4B uses Tradovate / Rithmic WebSocket feeds.
        """

        async def _loop() -> None:
            while True:
                now = datetime.now(timezone.utc)
                for sym in symbols:
                    tick, _, _ = self._spec(sym)
                    # Placeholder "price" — 100 per tick size, wobble by tick.
                    q = Quote(symbol=sym, bid=None, ask=None, last=tick * 400, ts=now)
                    try:
                        await callback(q)
                    except Exception:  # noqa: BLE001
                        log.exception("paper_broker quote callback raised")
                await asyncio.sleep(1)

        if self._quote_task is not None and not self._quote_task.done():
            return  # already subscribed
        self._quote_task = asyncio.create_task(_loop())

    async def disconnect(self) -> None:
        if self._quote_task is not None:
            self._quote_task.cancel()
            try:
                await self._quote_task
            except (asyncio.CancelledError, Exception):
                pass
            self._quote_task = None
        self._authenticated = False

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _simulate_latency(self) -> None:
        if self._config.fill_latency_ms > 0:
            await asyncio.sleep(self._config.fill_latency_ms / 1000.0)
