# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - order service contracts
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Order / fill / position contracts."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

OrderSource = Literal["strategy", "agent", "manual", "ensemble"]
OrderStatus = Literal["pending", "working", "filled", "cancelled", "rejected"]


class OrderIntent(BaseModel):
    """The single payload that every order-origination path produces.

    Strategies, agents, and the UI manual panel ALL emit this. The risk
    service's pre-trade check is source-agnostic.
    """

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    account_id: UUID
    symbol: str = Field(min_length=1, max_length=16)
    direction: Literal["long", "short"]
    contracts: int = Field(gt=0)
    entry_price: Decimal = Field(gt=Decimal("0"))
    stop_ticks: int = Field(gt=0)
    take_profit_ticks: int = Field(gt=0)
    source: OrderSource
    emitted_at: datetime


class Fill(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    order_id: UUID
    symbol: str
    qty: int
    price: Decimal
    pnl: Decimal = Decimal("0")
    kind: Literal["entry", "stop_loss", "take_profit", "manual_exit", "partial"]
    at: datetime


class Position(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    account_id: UUID
    symbol: str
    qty: int
    avg_price: Decimal
    opened_at: datetime
    last_update_at: datetime
