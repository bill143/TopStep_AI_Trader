"""/api/agents/* — agent runs, decision detail, memory semantic search."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.models.agent_decision import AgentDecisionModel
from app.persistence.repositories.account_repository import AccountRepository
from app.persistence.repositories.agent_decision_repository import AgentDecisionRepository
from app.persistence.repositories.agent_memory_repository import AgentMemoryRepository
from app.persistence.session import get_session
from app.services.api_gateway.auth_dep import require_user
from app.services.auth.stores import AuthUser


router = APIRouter()


class DecisionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    run_id: UUID
    symbol: str
    direction: str
    confidence: Decimal
    target_size_contracts: int
    emitted_at: datetime


class DecisionDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    run_id: UUID
    account_id: UUID
    symbol: str
    direction: str
    confidence: Decimal
    target_size_contracts: int
    rationale: str
    risk_flags: list[str]
    timeframe_minutes: int
    source_weights: dict[str, Any] | None
    token_usage: int
    emitted_at: datetime


class MemorySearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=2000)
    symbol: str | None = None
    k: int = Field(default=5, ge=1, le=20)


class MemoryHit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    symbol: str
    memory_kind: str
    summary: str
    distance: float
    observed_at: datetime


class MemorySearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    available: bool
    reason: str | None
    hits: list[MemoryHit]


async def _first_account(session: AsyncSession, user: AuthUser) -> UUID:
    accounts = await AccountRepository(session).list_for_owner(user.id)
    if not accounts:
        raise HTTPException(status_code=404, detail="no accounts for user")
    return accounts[0].id


@router.get("/runs", response_model=list[DecisionSummary])
async def list_runs(
    limit: int = 50,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> list[DecisionSummary]:
    user, _ = user_and_role
    account_id = await _first_account(session, user)
    limit = max(1, min(int(limit), 200))

    result = await session.execute(
        select(AgentDecisionModel)
        .where(AgentDecisionModel.account_id == account_id)
        .order_by(desc(AgentDecisionModel.emitted_at))
        .limit(limit)
    )
    rows = result.scalars().all()
    return [
        DecisionSummary(
            id=d.id,
            run_id=d.run_id,
            symbol=d.symbol,
            direction=d.direction,
            confidence=d.confidence,
            target_size_contracts=d.target_size_contracts,
            emitted_at=d.emitted_at,
        )
        for d in rows
    ]


@router.get("/decisions/{decision_id}", response_model=DecisionDetail)
async def decision_detail(
    decision_id: UUID,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> DecisionDetail:
    user, _ = user_and_role
    account_id = await _first_account(session, user)
    repo = AgentDecisionRepository(session)
    rec = await repo.get_by_id(decision_id)
    if rec is None or rec.account_id != account_id:
        raise HTTPException(status_code=404, detail="decision not found")
    return DecisionDetail(
        id=rec.id, run_id=rec.run_id, account_id=rec.account_id, symbol=rec.symbol,
        direction=rec.direction, confidence=rec.confidence,
        target_size_contracts=rec.target_size_contracts, rationale=rec.rationale,
        risk_flags=rec.risk_flags, timeframe_minutes=rec.timeframe_minutes,
        source_weights=rec.source_weights, token_usage=rec.token_usage,
        emitted_at=rec.emitted_at,
    )


@router.post("/memory/search", response_model=MemorySearchResponse)
async def memory_search(
    body: MemorySearchRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> MemorySearchResponse:
    user, _ = user_and_role
    account_id = await _first_account(session, user)

    embedding = getattr(request.app.state, "embedding_provider", None)
    if embedding is None or not embedding.available:
        return MemorySearchResponse(
            available=False,
            reason="embedding provider not configured (set OPENAI_API_KEY)",
            hits=[],
        )

    try:
        vec = await embedding.embed(body.query)
    except Exception as exc:  # noqa: BLE001
        return MemorySearchResponse(
            available=False, reason=f"embed failed: {exc}", hits=[]
        )

    repo = AgentMemoryRepository(session)
    hits = await repo.top_k_similar(
        account_id=account_id, symbol=body.symbol,
        query_embedding=vec, k=body.k,
    )
    return MemorySearchResponse(
        available=True,
        reason=None,
        hits=[
            MemoryHit(
                id=h.record.id, symbol=h.record.symbol,
                memory_kind=h.record.memory_kind,
                summary=h.record.summary,
                distance=h.distance,
                observed_at=h.record.observed_at,
            )
            for h in hits
        ],
    )
