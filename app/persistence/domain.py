"""Pydantic domain records returned by repositories.

These are the **internal** persistence-layer types — they carry fields the
public service contracts deliberately omit (``password_hash``, raw embeddings,
timestamps, etc.). Services convert domain records to public contracts at
their external boundary.

Reused public contracts:
    ``app.contracts.auth``           UserPublic
    ``app.contracts.vault``          EncryptedApiKey
    ``app.contracts.orders``         OrderIntent, Fill, Position
    ``app.contracts.agents``         AgentDecision
    ``app.contracts.risk``           PreTradeVerdict, RiskSnapshot
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class UserRecord(_Frozen):
    id: UUID
    email: EmailStr
    password_hash: str
    role: Literal["admin", "trader", "viewer"]
    mfa_secret_encrypted: str | None
    mfa_enabled: bool
    recovery_codes_hashed: str | None
    disabled_at: datetime | None
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AuthSessionRecord(_Frozen):
    id: UUID
    user_id: UUID
    refresh_token_hash: str
    user_agent: str | None
    ip_address: str | None
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime


class AccountRecord(_Frozen):
    id: UUID
    owner_id: UUID
    label: str
    phase: Literal["combine", "pa", "funded"]
    starting_balance: Decimal
    tdd_amount: Decimal
    mll_amount: Decimal
    consistency_limit_pct: Decimal
    broker_binding: Literal["paper", "tradovate", "rithmic", "ninjatrader_observe"] = "paper"
    active: bool = True
    created_at: datetime


class SymbolRecord(_Frozen):
    symbol: str
    display_name: str
    asset_class: str
    tick_size: Decimal
    tick_value: Decimal
    commission_per_contract: Decimal
    multiplier: Decimal
    tradable: bool


class OrderRecord(_Frozen):
    id: UUID
    client_id: str
    run_id: UUID
    account_id: UUID
    strategy_id: UUID | None
    agent_decision_id: UUID | None
    symbol: str
    direction: Literal["long", "short"]
    source: Literal["strategy", "agent", "manual", "ensemble"]
    status: Literal["pending", "working", "filled", "cancelled", "rejected"]
    contracts: int
    entry_price: Decimal
    stop_ticks: int
    take_profit_ticks: int
    broker: str
    broker_order_id: str | None
    rejected_reason: str | None
    emitted_at: datetime
    submitted_at: datetime | None
    filled_at: datetime | None


class FillRecord(_Frozen):
    id: UUID
    order_id: UUID
    symbol: str
    qty: int
    price: Decimal
    commission: Decimal
    pnl: Decimal
    kind: Literal["entry", "stop_loss", "take_profit", "manual_exit", "partial"]
    at: datetime


class AgentDecisionRecord(_Frozen):
    id: UUID
    run_id: UUID
    account_id: UUID
    symbol: str
    direction: Literal["long", "short", "hold"]
    confidence: Decimal
    target_size_contracts: int
    rationale: str
    risk_flags: list[str]
    timeframe_minutes: int
    debate_transcript_id: UUID | None
    source_weights: dict[str, Any] | None
    token_usage: int
    emitted_at: datetime


class AgentMemoryRecord(_Frozen):
    id: UUID
    account_id: UUID
    source_decision_id: UUID | None
    symbol: str
    memory_kind: str
    summary: str
    embedding: list[float]
    meta: dict[str, Any] | None
    observed_at: datetime


class AgentMemoryHit(_Frozen):
    """Result of a similarity search — record plus cosine distance."""

    record: AgentMemoryRecord
    distance: float = Field(ge=0.0)


class RiskEventRecord(_Frozen):
    id: UUID
    account_id: UUID
    order_id: UUID | None
    approved: bool
    projected_equity_on_stop: Decimal
    projected_risk_dollars: Decimal
    tdd_breach_projected: bool
    mll_breach_projected: bool
    consistency_violation_projected: bool
    vetoes: list[str]
    notes: str | None
    evaluated_at: datetime


class AuditEventRecord(_Frozen):
    id: UUID
    actor_user_id: UUID | None
    action: str
    object_kind: str | None
    object_id: str | None
    reason: str | None
    ip_address: str | None
    user_agent: str | None
    meta: dict[str, Any] | None
    occurred_at: datetime


class PnlSnapshotRecord(_Frozen):
    id: UUID
    account_id: UUID
    captured_at: datetime
    equity: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    tdd_headroom: Decimal
    mll_headroom: Decimal
    daily_pnl: Decimal


class MarketDataBarRecord(_Frozen):
    symbol: str
    timeframe_minutes: int
    bar_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    source: str
