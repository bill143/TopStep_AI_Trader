"""/api/strategies/* — strategy CRUD.

Strategies are persistent rule configurations that define entry/exit logic,
position sizing, and TopStep-compliant risk parameters. They are stored in the
database and referenced by the agent graph and backtest engine.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.api_gateway.auth_dep import require_user
from app.services.auth.stores import AuthUser

router = APIRouter()


# ── Models ───────────────────────────────────────────────────────────────

class StrategyBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    symbol: str = Field(min_length=1, max_length=16)
    timeframe_minutes: int = Field(ge=1, le=1440)
    direction_bias: Literal["long_only", "short_only", "both"] = "both"
    max_contracts: int = Field(ge=1, le=75)
    stop_ticks: int = Field(ge=1, le=200)
    take_profit_ticks: int = Field(ge=1, le=500)
    enabled: bool = True
    tags: list[str] = Field(default_factory=list, max_length=10)


class StrategyCreate(StrategyBase):
    pass


class StrategyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    symbol: str | None = Field(default=None, min_length=1, max_length=16)
    timeframe_minutes: int | None = Field(default=None, ge=1, le=1440)
    direction_bias: Literal["long_only", "short_only", "both"] | None = None
    max_contracts: int | None = Field(default=None, ge=1, le=75)
    stop_ticks: int | None = Field(default=None, ge=1, le=200)
    take_profit_ticks: int | None = Field(default=None, ge=1, le=500)
    enabled: bool | None = None
    tags: list[str] | None = Field(default=None, max_length=10)


class StrategyResponse(StrategyBase):
    id: UUID
    owner_id: UUID
    created_at: datetime
    updated_at: datetime


# ── In-memory store (until DB migration in 4B-3) ────────────────────────
# The persistence layer has 22 tables; strategies aren't one of them yet.
# This in-memory store lets the UI work end-to-end while the migration is
# deferred. Thread-safe via GIL for the single-worker dev server.

_strategies: dict[UUID, dict] = {}


def reset_strategies_store() -> None:
    """Test helper — clear the in-memory store."""
    _strategies.clear()


@router.get("/", response_model=list[StrategyResponse])
async def list_strategies(
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> list[StrategyResponse]:
    user, _ = user_and_role
    return [
        StrategyResponse(**s)
        for s in _strategies.values()
        if s["owner_id"] == user.id
    ]


@router.post("/", response_model=StrategyResponse, status_code=201)
async def create_strategy(
    body: StrategyCreate,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> StrategyResponse:
    user, _ = user_and_role
    now = datetime.now(timezone.utc)
    sid = uuid4()
    rec = {
        **body.model_dump(),
        "id": sid,
        "owner_id": user.id,
        "created_at": now,
        "updated_at": now,
    }
    _strategies[sid] = rec
    return StrategyResponse(**rec)


@router.get("/{strategy_id}", response_model=StrategyResponse)
async def get_strategy(
    strategy_id: UUID,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> StrategyResponse:
    user, _ = user_and_role
    s = _strategies.get(strategy_id)
    if not s or s["owner_id"] != user.id:
        raise HTTPException(status_code=404, detail="strategy not found")
    return StrategyResponse(**s)


@router.patch("/{strategy_id}", response_model=StrategyResponse)
async def update_strategy(
    strategy_id: UUID,
    body: StrategyUpdate,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> StrategyResponse:
    user, _ = user_and_role
    s = _strategies.get(strategy_id)
    if not s or s["owner_id"] != user.id:
        raise HTTPException(status_code=404, detail="strategy not found")
    updates = body.model_dump(exclude_unset=True)
    s.update(updates)
    s["updated_at"] = datetime.now(timezone.utc)
    return StrategyResponse(**s)


@router.delete("/{strategy_id}", status_code=204)
async def delete_strategy(
    strategy_id: UUID,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> None:
    user, _ = user_and_role
    s = _strategies.get(strategy_id)
    if not s or s["owner_id"] != user.id:
        raise HTTPException(status_code=404, detail="strategy not found")
    del _strategies[strategy_id]
