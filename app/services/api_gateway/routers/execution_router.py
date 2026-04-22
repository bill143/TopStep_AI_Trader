"""/api/execution/* — orders, positions, fills, mode toggle."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.models.fill import FillModel
from app.persistence.repositories.account_repository import AccountRepository
from app.persistence.repositories.order_repository import OrderRepository
from app.persistence.repositories.position_repository import PositionRepository
from app.persistence.session import get_session
from app.services.api_gateway.auth_dep import require_user
from app.services.auth.stores import AuthUser


router = APIRouter()


class OrderRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    symbol: str
    direction: str
    source: str
    status: str
    contracts: int
    entry_price: Decimal
    stop_ticks: int
    take_profit_ticks: int
    broker: str
    broker_order_id: str | None
    rejected_reason: str | None
    emitted_at: datetime
    filled_at: datetime | None


class PositionRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: UUID
    symbol: str
    qty: int
    avg_price: Decimal
    opened_at: datetime
    last_update_at: datetime


class FillRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    order_id: UUID
    symbol: str
    qty: int
    price: Decimal
    commission: Decimal
    pnl: Decimal
    kind: str
    at: datetime


class ModeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: UUID
    broker_binding: Literal["paper", "tradovate", "rithmic", "ninjatrader_observe"]


class ModeChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    broker_binding: Literal["paper", "tradovate", "rithmic", "ninjatrader_observe"]
    reason: str = Field(min_length=1, max_length=500)
    mfa_code: str | None = Field(default=None, pattern=r"^[0-9]{6}$")


async def _first_account(session: AsyncSession, user: AuthUser) -> UUID:
    accounts = await AccountRepository(session).list_for_owner(user.id)
    if not accounts:
        raise HTTPException(status_code=404, detail="no accounts for user")
    return accounts[0].id


@router.get("/orders", response_model=list[OrderRow])
async def list_orders(
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> list[OrderRow]:
    user, _ = user_and_role
    account_id = await _first_account(session, user)
    limit = max(1, min(int(limit), 500))
    recs = await OrderRepository(session).list_recent_for_account(account_id, limit=limit)
    return [OrderRow(**rec.model_dump()) for rec in recs]


@router.get("/positions", response_model=list[PositionRow])
async def list_positions(
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> list[PositionRow]:
    user, _ = user_and_role
    account_id = await _first_account(session, user)
    positions = await PositionRepository(session).list_for_account(account_id)
    return [
        PositionRow(
            account_id=p.account_id, symbol=p.symbol, qty=p.qty,
            avg_price=p.avg_price, opened_at=p.opened_at,
            last_update_at=p.last_update_at,
        )
        for p in positions
    ]


@router.get("/fills", response_model=list[FillRow])
async def list_fills(
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> list[FillRow]:
    user, _ = user_and_role
    account_id = await _first_account(session, user)
    limit = max(1, min(int(limit), 500))

    # Fills joined by account → order_id.
    from app.persistence.models.order import OrderModel

    result = await session.execute(
        select(FillModel)
        .join(OrderModel, FillModel.order_id == OrderModel.id)
        .where(OrderModel.account_id == account_id)
        .order_by(desc(FillModel.at))
        .limit(limit)
    )
    rows = result.scalars().all()
    return [
        FillRow(
            id=f.id, order_id=f.order_id, symbol=f.symbol, qty=f.qty,
            price=f.price, commission=f.commission, pnl=f.pnl, kind=f.kind,
            at=f.at,
        )
        for f in rows
    ]


@router.get("/mode", response_model=ModeResponse)
async def get_mode(
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> ModeResponse:
    user, _ = user_and_role
    account_id = await _first_account(session, user)
    account = await AccountRepository(session).get_by_id(account_id)
    assert account is not None
    return ModeResponse(account_id=account_id, broker_binding=account.broker_binding)  # type: ignore[arg-type]


@router.post("/mode", response_model=ModeResponse)
async def set_mode(
    body: ModeChangeRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> ModeResponse:
    user, role = user_and_role
    # Flipping AWAY from paper requires admin + MFA + reason.
    if body.broker_binding != "paper":
        if role != "admin":
            raise HTTPException(status_code=403, detail="admin role required for non-paper mode")
        if user.mfa_enabled:
            if not body.mfa_code:
                raise HTTPException(status_code=401, detail="MFA code required")
            from app.services.auth.mfa import MfaService

            if not MfaService().verify(user.mfa_secret or "", body.mfa_code):
                raise HTTPException(status_code=401, detail="invalid MFA code")
        else:
            raise HTTPException(status_code=403, detail="MFA must be enrolled for live mode")

    account_id = await _first_account(session, user)
    await AccountRepository(session).set_broker_binding(
        account_id, broker_binding=body.broker_binding
    )

    # Audit log
    from app.persistence.repositories.audit_event_repository import AuditEventRepository

    audit = AuditEventRepository(session)
    await audit.log(
        action="broker_binding_changed",
        actor_user_id=user.id,
        object_kind="account",
        object_id=str(account_id),
        reason=body.reason,
        meta={"new_broker_binding": body.broker_binding},
        occurred_at=datetime.now(timezone.utc),
    )
    await session.commit()
    return ModeResponse(account_id=account_id, broker_binding=body.broker_binding)


# ── POST /manual — manual order via OrderPipeline ────────────────────────

class ManualOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: str = Field(min_length=1, max_length=16)
    direction: Literal["long", "short"]
    contracts: int = Field(gt=0)
    entry_price: Decimal = Field(gt=0)
    stop_ticks: int = Field(gt=0)
    take_profit_ticks: int = Field(gt=0)
    mfa_code: str | None = Field(default=None, pattern=r"^[0-9]{6}$")
    reason: str = Field(default="manual order", min_length=1, max_length=500)


class EnsembleDecisionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction: str
    confidence_100: int
    tier: str
    size_contracts: int
    rationale: str


class ConstitutionalVerdictResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: bool
    violations: list[dict[str, str | None]]
    notes: str


class RoutingResultResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    vetoes: list[str]
    order_id: str | None = None
    broker_order_id: str | None = None


class ManualOrderResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    placed: bool
    vetoes: list[str]
    ensemble_decision: EnsembleDecisionResponse
    constitutional_verdict: ConstitutionalVerdictResponse | None
    routing_result: RoutingResultResponse | None


@router.post("/manual", response_model=ManualOrderResponse, status_code=status.HTTP_200_OK)
async def submit_manual_order(
    body: ManualOrderRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> ManualOrderResponse:
    """Submit a manual order through the full pipeline (constitutional + risk gate).

    Access rules:
    - **Paper mode**: requires ``trader`` or ``admin`` role.
    - **Live mode**: requires ``admin`` role + valid MFA code.

    The pipeline is resolved from ``request.app.state.manual_order_handler`` —
    an async callable ``(OrderIntent, user_id, session) -> PipelineResult``.
    Tests inject a mock; production wires the real OrderPipeline in lifespan.
    """
    user, role = user_and_role
    account_id = await _first_account(session, user)

    # Check broker binding → determine mode
    account = await AccountRepository(session).get_by_id(account_id)
    assert account is not None
    is_live = account.broker_binding != "paper"

    # Live mode: admin + MFA required
    if is_live:
        if role != "admin":
            raise HTTPException(status_code=403, detail="admin role required for live mode orders")
        if not user.mfa_enabled or not user.mfa_secret:
            raise HTTPException(status_code=403, detail="MFA must be enrolled for live mode orders")
        if not body.mfa_code:
            raise HTTPException(status_code=401, detail="MFA code required for live mode orders")
        from app.services.auth.mfa import MfaService

        if not MfaService().verify(user.mfa_secret, body.mfa_code):
            raise HTTPException(status_code=401, detail="invalid MFA code")
    else:
        # Paper mode: trader or admin
        if role not in ("admin", "trader"):
            raise HTTPException(status_code=403, detail="trader or admin role required")

    # Build OrderIntent
    from app.contracts.orders import OrderIntent

    now = datetime.now(timezone.utc)
    intent = OrderIntent(
        run_id=UUID(int=0),  # Manual orders don't have a run_id
        account_id=account_id,
        symbol=body.symbol,
        direction=body.direction,
        contracts=body.contracts,
        entry_price=body.entry_price,
        stop_ticks=body.stop_ticks,
        take_profit_ticks=body.take_profit_ticks,
        source="manual",
        emitted_at=now,
    )

    # Delegate to the pipeline handler (injected via app.state)
    handler = getattr(request.app.state, "manual_order_handler", None)
    if handler is None:
        raise HTTPException(
            status_code=503,
            detail="order pipeline not initialized — check lifespan startup",
        )

    result = await handler(intent, user.id, session)

    # Audit log for the manual submission
    from app.persistence.repositories.audit_event_repository import AuditEventRepository

    audit_repo = AuditEventRepository(session)
    await audit_repo.log(
        action="manual_order_submitted",
        actor_user_id=user.id,
        object_kind="order_intent",
        object_id=str(intent.run_id),
        reason=body.reason,
        meta={
            "symbol": body.symbol,
            "direction": body.direction,
            "contracts": body.contracts,
            "pipeline_status": result.status,
            "placed": result.placed,
            "is_live": is_live,
        },
        occurred_at=now,
    )
    await session.commit()

    # Build response
    ensemble_resp = EnsembleDecisionResponse(
        direction=result.ensemble_decision.direction,
        confidence_100=result.ensemble_decision.confidence_100,
        tier=result.ensemble_decision.tier,
        size_contracts=result.ensemble_decision.size_contracts,
        rationale=result.ensemble_decision.rationale,
    )

    const_resp = None
    if result.constitutional_verdict is not None:
        const_resp = ConstitutionalVerdictResponse(
            approved=result.constitutional_verdict.approved,
            violations=[
                {
                    "principle_id": v.principle_id,
                    "severity": v.severity,
                    "reasoning": v.reasoning,
                }
                for v in result.constitutional_verdict.violations
            ],
            notes=result.constitutional_verdict.notes,
        )

    routing_resp = None
    if result.routing_result is not None:
        routing_resp = RoutingResultResponse(
            status=result.routing_result.status,
            vetoes=list(result.routing_result.vetoes),
            order_id=str(result.routing_result.order.id) if result.routing_result.order else None,
            broker_order_id=result.routing_result.ack.broker_order_id if result.routing_result.ack else None,
        )

    return ManualOrderResponse(
        status=result.status,
        placed=result.placed,
        vetoes=result.vetoes,
        ensemble_decision=ensemble_resp,
        constitutional_verdict=const_resp,
        routing_result=routing_resp,
    )
