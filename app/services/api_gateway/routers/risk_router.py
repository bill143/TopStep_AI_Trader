"""/api/risk/* — TopStep risk snapshot, compliance log, kill switch."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.models.audit_event import AuditEvent
from app.persistence.models.risk_event import RiskEvent
from app.persistence.models.topstep_compliance_log import TopstepComplianceLog
from app.persistence.repositories.account_repository import AccountRepository
from app.persistence.session import get_session
from app.services.api_gateway.auth_dep import require_user
from app.services.auth.stores import AuthUser


router = APIRouter()


class RiskSnapshotResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: UUID
    phase: Literal["combine", "pa", "funded"]
    current_equity: Decimal
    tdd_amount: Decimal
    tdd_headroom: Decimal
    mll_amount: Decimal
    mll_headroom: Decimal
    consistency_limit_pct: Decimal
    daily_pnl: Decimal
    kill_switch_state: Literal["armed", "tripped"]
    broker_binding: Literal["paper", "tradovate", "rithmic", "ninjatrader_observe"]
    snapshot_at: datetime


class ComplianceLogRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    rule: str
    passed: bool
    reason: str | None
    context: dict[str, Any] | None
    evaluated_at: datetime


class ComplianceLogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: UUID
    entries: list[ComplianceLogRow]
    total: int


class PreTradeSimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: str = Field(min_length=1, max_length=16)
    direction: Literal["long", "short"]
    contracts: int = Field(gt=0, le=50)
    entry_price: Decimal = Field(gt=Decimal("0"))
    stop_ticks: int = Field(gt=0, le=400)


class PreTradeSimResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: bool
    vetoes: list[str]
    projected_equity_on_stop: Decimal
    projected_risk_dollars: Decimal


class KillSwitchStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["armed", "tripped"]
    last_reason: str | None
    last_tripped_at: datetime | None


class KillSwitchTripRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)
    mfa_code: str | None = Field(default=None, pattern=r"^[0-9]{6}$")


async def _first_account_for_user(
    session: AsyncSession, user: AuthUser
) -> UUID:
    repo = AccountRepository(session)
    accounts = await repo.list_for_owner(user.id)
    if not accounts:
        raise HTTPException(status_code=404, detail="no accounts for user")
    return accounts[0].id


@router.get("/snapshot", response_model=RiskSnapshotResponse)
async def risk_snapshot(
    request: Request,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> RiskSnapshotResponse:
    user, _ = user_and_role
    account_id = await _first_account_for_user(session, user)

    account_repo = AccountRepository(session)
    account = await account_repo.get_by_id(account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="account not found")

    # For 4B-1 we compute equity from starting_balance + latest pnl_snapshot.daily_pnl
    # A real engine updates pnl_snapshots on every fill — 4B-2 will wire that.
    from app.persistence.repositories.pnl_repository import PnlRepository

    pnl_repo = PnlRepository(session)
    latest = await pnl_repo.latest_for_account(account_id)
    if latest is not None:
        current_equity = latest.equity
        daily_pnl = latest.daily_pnl
        tdd_headroom = latest.tdd_headroom
        mll_headroom = latest.mll_headroom
    else:
        current_equity = account.starting_balance
        daily_pnl = Decimal("0")
        tdd_headroom = account.tdd_amount
        mll_headroom = account.mll_amount

    kill_switch = getattr(request.app.state, "kill_switch", None)
    ks_state = "tripped" if (kill_switch and kill_switch.orders_blocked) else "armed"

    return RiskSnapshotResponse(
        account_id=account_id,
        phase=account.phase,  # type: ignore[arg-type]
        current_equity=current_equity,
        tdd_amount=account.tdd_amount,
        tdd_headroom=tdd_headroom,
        mll_amount=account.mll_amount,
        mll_headroom=mll_headroom,
        consistency_limit_pct=account.consistency_limit_pct,
        daily_pnl=daily_pnl,
        kill_switch_state=ks_state,  # type: ignore[arg-type]
        broker_binding=account.broker_binding,  # type: ignore[arg-type]
        snapshot_at=datetime.now(timezone.utc),
    )


@router.get("/compliance-log", response_model=ComplianceLogResponse)
async def compliance_log(
    request: Request,
    limit: int = 50,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> ComplianceLogResponse:
    user, _ = user_and_role
    account_id = await _first_account_for_user(session, user)
    limit = max(1, min(int(limit), 200))

    result = await session.execute(
        select(TopstepComplianceLog)
        .where(TopstepComplianceLog.account_id == account_id)
        .order_by(desc(TopstepComplianceLog.evaluated_at))
        .limit(limit)
    )
    rows = result.scalars().all()
    entries = [
        ComplianceLogRow(
            id=r.id,
            rule=r.rule,
            passed=r.passed,
            reason=r.reason,
            context=r.context,
            evaluated_at=r.evaluated_at,
        )
        for r in rows
    ]
    count_result = await session.execute(
        select(TopstepComplianceLog.id).where(TopstepComplianceLog.account_id == account_id)
    )
    total = len(count_result.scalars().all())
    return ComplianceLogResponse(account_id=account_id, entries=entries, total=total)


@router.post("/simulate", response_model=PreTradeSimResponse)
async def simulate(
    body: PreTradeSimRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> PreTradeSimResponse:
    """Pre-trade simulator — cheap worst-case projection against TopStep rules.

    For 4B-1 we perform the calculation inline without instantiating the full
    Step-1 ledger (that requires per-bar equity history). We use:
      * per-contract tick_value from the symbols table
      * commission_per_contract from the symbols table
      * current equity from the latest pnl snapshot (or starting balance)
    """
    user, _ = user_and_role
    account_id = await _first_account_for_user(session, user)

    from app.persistence.models.symbol import Symbol

    sym_row = (
        await session.execute(select(Symbol).where(Symbol.symbol == body.symbol))
    ).scalar_one_or_none()
    if sym_row is None:
        raise HTTPException(status_code=404, detail=f"symbol {body.symbol!r} unknown")

    account = await AccountRepository(session).get_by_id(account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="account not found")

    from app.persistence.repositories.pnl_repository import PnlRepository

    latest = await PnlRepository(session).latest_for_account(account_id)
    equity = latest.equity if latest else account.starting_balance

    risk = (
        Decimal(body.stop_ticks + 1) * sym_row.tick_value * Decimal(body.contracts)
        + sym_row.commission_per_contract * Decimal(body.contracts)
    )
    projected = equity - risk
    vetoes: list[str] = []
    tdd_floor = account.starting_balance - account.tdd_amount
    mll_floor = account.starting_balance - account.mll_amount
    if projected <= tdd_floor:
        vetoes.append(f"TDD breach projected: projected_equity={projected} <= floor={tdd_floor}")
    if projected <= mll_floor:
        vetoes.append(f"MLL breach projected: projected_equity={projected} <= mll_floor={mll_floor}")

    return PreTradeSimResponse(
        approved=len(vetoes) == 0,
        vetoes=vetoes,
        projected_equity_on_stop=projected,
        projected_risk_dollars=risk,
    )


@router.get("/kill-switch", response_model=KillSwitchStatusResponse)
async def kill_switch_status(
    request: Request,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> KillSwitchStatusResponse:
    ks = getattr(request.app.state, "kill_switch", None)
    if ks is None:
        return KillSwitchStatusResponse(state="armed", last_reason=None, last_tripped_at=None)
    last = ks.last_trip
    return KillSwitchStatusResponse(
        state="tripped" if ks.orders_blocked else "armed",
        last_reason=last.reason.value if last else None,
        last_tripped_at=last.tripped_at_utc if last else None,
    )


@router.post("/kill-switch/trip", status_code=status.HTTP_200_OK)
async def kill_switch_trip(
    body: KillSwitchTripRequest,
    request: Request,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
):
    from risk.kill_switch.unified_kill_switch import TripReason

    user, _ = user_and_role
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="admin role required")

    ks = getattr(request.app.state, "kill_switch", None)
    if ks is None:
        raise HTTPException(status_code=503, detail="kill switch not initialised")

    # MFA required if enrolled.
    if user.mfa_enabled:
        if not body.mfa_code:
            raise HTTPException(status_code=401, detail="MFA code required")
        from app.services.auth.mfa import MfaService

        mfa = MfaService()
        if not mfa.verify(user.mfa_secret or "", body.mfa_code):
            raise HTTPException(status_code=401, detail="invalid MFA code")

    trip = await ks.trip(
        TripReason.MANUAL,
        message=body.reason,
        context={"actor": str(user.id), "source": "ui"},
    )
    return {
        "state": "tripped",
        "reason": trip.reason.value,
        "orders_cancelled": trip.orders_cancelled,
        "positions_flattened": trip.positions_flattened,
        "tripped_at_utc": trip.tripped_at_utc.isoformat(),
    }


# Silence ruff on imports retained for type-ref parity
_ = (AuditEvent, RiskEvent)
