"""Order router — the TopStep risk choke point.

Every OrderIntent — from strategies, agents, ensemble fusion, or the UI
manual panel — passes through this router. The router:

1. Runs the pre-trade TopStep gate (TDD / MLL / consistency).
2. Runs the news-blackout gate.
3. Runs the kill-switch gate.
4. Persists a ``RiskEvent`` for every verdict (approved or vetoed).
5. If approved:
    a. Persists the ``Order`` row (status=pending).
    b. Calls ``broker.place_order``.
    c. Persists the ``Fill`` row on ack.
    d. Marks the order filled (paper mode instant-fills).
    e. Writes an audit event.
6. If vetoed:
    a. Writes an audit event with the vetoes.
    b. Does NOT submit.

Step 4B will layer Redis pub/sub for WS broadcast on top of these writes.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from app.contracts.orders import OrderIntent
from app.execution.broker_interface import (
    BrokerAdapter,
    BrokerOrderAck,
    OrderRejected,
)
from app.persistence.domain import OrderRecord, RiskEventRecord
from app.persistence.repositories.audit_event_repository import AuditEventRepository
from app.persistence.repositories.fill_repository import FillRepository
from app.persistence.repositories.order_repository import OrderRepository
from app.persistence.repositories.risk_event_repository import RiskEventRepository
from risk.compliance.news_blackout import NewsBlackoutService
from risk.kill_switch.unified_kill_switch import KillSwitchState, UnifiedKillSwitch
from app.core.pre_trade_simulator import (
    PreTradeSimulator,
    PreTradeVerdict,
    TradeProposal,
)


log = logging.getLogger(__name__)


RoutingStatus = Literal["approved_and_filled", "approved_rejected_by_broker", "vetoed"]


@dataclass(frozen=True)
class AccountContext:
    """Everything the router needs to know about the account placing the order.

    Built once per request by the caller; held on the stack for the lifetime
    of one route() call.
    """

    account_id: UUID
    current_equity: Decimal
    commission_per_contract: Decimal
    actor_user_id: UUID | None = None
    agent_decision_id: UUID | None = None
    strategy_id: UUID | None = None


@dataclass(frozen=True)
class RoutingResult:
    status: RoutingStatus
    intent: OrderIntent
    verdict: PreTradeVerdict | None
    order: OrderRecord | None
    ack: BrokerOrderAck | None
    risk_event: RiskEventRecord
    vetoes: list[str] = field(default_factory=list)

    @property
    def approved(self) -> bool:
        return self.status.startswith("approved")


class OrderRouter:
    """Composable pipeline: risk gate → broker adapter → persistence.

    All collaborators are injected so the router is unit-testable with
    deterministic stubs.
    """

    def __init__(
        self,
        *,
        broker: BrokerAdapter,
        kill_switch: UnifiedKillSwitch,
        news_blackout: NewsBlackoutService,
        order_repo: OrderRepository,
        fill_repo: FillRepository,
        risk_repo: RiskEventRepository,
        audit_repo: AuditEventRepository,
    ) -> None:
        self._broker = broker
        self._kill = kill_switch
        self._blackout = news_blackout
        self._orders = order_repo
        self._fills = fill_repo
        self._risk = risk_repo
        self._audit = audit_repo

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def route(
        self,
        intent: OrderIntent,
        *,
        ctx: AccountContext,
        pre_trade: PreTradeSimulator,
        now: datetime | None = None,
    ) -> RoutingResult:
        """Run the full pipeline for a single intent. Returns a RoutingResult."""
        now = now or datetime.now(timezone.utc)

        # -----  Kill switch --------------------------------------------
        if self._kill.state is KillSwitchState.TRIPPED:
            return await self._veto(
                intent=intent,
                ctx=ctx,
                vetoes=["kill_switch_tripped"],
                verdict=None,
                now=now,
            )

        # -----  News blackout ------------------------------------------
        if self._blackout.is_blocked(intent.symbol, now):
            hit = self._blackout.check(intent.symbol, now)
            reason = (
                f"news_blackout:{hit.event.kind}:{hit.event.when_utc.isoformat()}"
                if hit
                else "news_blackout"
            )
            return await self._veto(
                intent=intent,
                ctx=ctx,
                vetoes=[reason],
                verdict=None,
                now=now,
            )

        # -----  Pre-trade simulator ------------------------------------
        proposal = TradeProposal(
            symbol=intent.symbol,
            direction=intent.direction,
            contracts=intent.contracts,
            entry_price=intent.entry_price,
            stop_ticks=intent.stop_ticks,
            commission_per_contract=ctx.commission_per_contract,
        )
        verdict = pre_trade.check(proposal=proposal, current_equity=ctx.current_equity)
        if not verdict.approved:
            return await self._veto(
                intent=intent,
                ctx=ctx,
                vetoes=list(verdict.vetoes),
                verdict=verdict,
                now=now,
            )

        # -----  Persist approved risk event ----------------------------
        risk_event = await self._risk.log(
            account_id=ctx.account_id,
            order_id=None,
            approved=True,
            projected_equity_on_stop=verdict.projected_equity_on_stop,
            projected_risk_dollars=verdict.projected_risk_dollars,
            tdd_breach_projected=verdict.tdd_breach_projected,
            mll_breach_projected=verdict.mll_breach_projected,
            consistency_violation_projected=verdict.consistency_violation_projected,
            vetoes=[],
            notes=None,
            evaluated_at=now,
        )

        # -----  Persist pending order ----------------------------------
        client_id = f"ord-{uuid4().hex[:16]}"
        order = await self._orders.create_from_intent(
            intent,
            broker=self._broker.name,
            client_id=client_id,
            agent_decision_id=ctx.agent_decision_id,
            strategy_id=ctx.strategy_id,
        )

        # -----  Submit to broker ---------------------------------------
        try:
            ack = await self._broker.place_order(intent, client_id=client_id)
        except OrderRejected as exc:
            await self._orders.mark_rejected(order.id, reason=exc.reason)
            await self._audit.log(
                action="order_rejected_by_broker",
                actor_user_id=ctx.actor_user_id,
                object_kind="order",
                object_id=str(order.id),
                reason=exc.reason,
                meta={"broker": self._broker.name, "intent_symbol": intent.symbol},
                occurred_at=now,
            )
            return RoutingResult(
                status="approved_rejected_by_broker",
                intent=intent,
                verdict=verdict,
                order=order,
                ack=None,
                risk_event=risk_event,
                vetoes=[f"broker_rejected:{exc.reason}"],
            )

        if not ack.accepted:
            await self._orders.mark_rejected(order.id, reason=ack.rejected_reason or "unknown")
            await self._audit.log(
                action="order_rejected_by_broker",
                actor_user_id=ctx.actor_user_id,
                object_kind="order",
                object_id=str(order.id),
                reason=ack.rejected_reason or "unknown",
                meta={"broker": self._broker.name, "intent_symbol": intent.symbol},
                occurred_at=now,
            )
            return RoutingResult(
                status="approved_rejected_by_broker",
                intent=intent,
                verdict=verdict,
                order=order,
                ack=ack,
                risk_event=risk_event,
                vetoes=[f"broker_rejected:{ack.rejected_reason}"],
            )

        # Broker accepted. Mark order working → filled (paper is instant-fill).
        await self._orders.mark_working(order.id, broker_order_id=ack.broker_order_id)

        if ack.status == "filled":
            # Paper fill: write a Fill row using the entry price the broker returned.
            # Real fill price lives in broker_order_id record; for paper we
            # reconstruct from intent + slippage.
            await self._fills.insert(
                order_id=order.id,
                symbol=intent.symbol,
                qty=intent.contracts if intent.direction == "long" else -intent.contracts,
                price=intent.entry_price,
                commission=ctx.commission_per_contract * Decimal(intent.contracts),
                pnl=Decimal("0"),  # entry; P&L materialises on stop/TP
                kind="entry",
                at=now,
            )
            await self._orders.mark_filled(order.id)

        await self._audit.log(
            action="order_placed",
            actor_user_id=ctx.actor_user_id,
            object_kind="order",
            object_id=str(order.id),
            reason=None,
            meta={
                "broker": self._broker.name,
                "symbol": intent.symbol,
                "direction": intent.direction,
                "contracts": intent.contracts,
                "source": intent.source,
                "broker_order_id": ack.broker_order_id,
            },
            occurred_at=now,
        )

        return RoutingResult(
            status="approved_and_filled",
            intent=intent,
            verdict=verdict,
            order=order,
            ack=ack,
            risk_event=risk_event,
            vetoes=[],
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _veto(
        self,
        *,
        intent: OrderIntent,
        ctx: AccountContext,
        vetoes: list[str],
        verdict: PreTradeVerdict | None,
        now: datetime,
    ) -> RoutingResult:
        projected_eq = verdict.projected_equity_on_stop if verdict else ctx.current_equity
        projected_risk = verdict.projected_risk_dollars if verdict else Decimal("0")
        tdd_p = bool(verdict and verdict.tdd_breach_projected)
        mll_p = bool(verdict and verdict.mll_breach_projected)
        cons_p = bool(verdict and verdict.consistency_violation_projected)

        risk_event = await self._risk.log(
            account_id=ctx.account_id,
            order_id=None,
            approved=False,
            projected_equity_on_stop=projected_eq,
            projected_risk_dollars=projected_risk,
            tdd_breach_projected=tdd_p,
            mll_breach_projected=mll_p,
            consistency_violation_projected=cons_p,
            vetoes=list(vetoes),
            notes=None,
            evaluated_at=now,
        )
        await self._audit.log(
            action="order_vetoed",
            actor_user_id=ctx.actor_user_id,
            object_kind="order_intent",
            object_id=None,
            reason="; ".join(vetoes),
            meta={
                "symbol": intent.symbol,
                "direction": intent.direction,
                "contracts": intent.contracts,
                "source": intent.source,
            },
            occurred_at=now,
        )
        log.info(
            "order_router.veto account=%s symbol=%s vetoes=%s",
            ctx.account_id,
            intent.symbol,
            vetoes,
        )
        return RoutingResult(
            status="vetoed",
            intent=intent,
            verdict=verdict,
            order=None,
            ack=None,
            risk_event=risk_event,
            vetoes=list(vetoes),
        )
