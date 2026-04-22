"""Unit tests for the TopStep risk-gated OrderRouter.

Covers every vetoing path + the happy path. Targets 100% branch coverage of
``app.execution.order_router``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.contracts.orders import OrderIntent
from app.execution.broker_interface import (
    BrokerAdapter,
    BrokerAccountSnapshot,
    BrokerCancelAck,
    BrokerOrder,
    BrokerOrderAck,
    BrokerPosition,
    OrderRejected,
    Quote,
    QuoteCallback,
)
from app.execution.order_router import AccountContext, OrderRouter
from risk.compliance.news_blackout import NewsBlackoutService
from risk.kill_switch.unified_kill_switch import KillSwitchState, UnifiedKillSwitch


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------


@dataclass
class _MfaVerifier:
    ok: bool = True

    def verify(self, authoriser: str, token: str) -> bool:
        return bool(authoriser and token and self.ok)


@dataclass
class _BrokerHooks:
    cancel_calls: int = 0
    flatten_calls: int = 0

    async def cancel_all_working_orders(self) -> int:
        self.cancel_calls += 1
        return 0

    async def flatten_all_positions(self) -> int:
        self.flatten_calls += 1
        return 0


def _make_kill_switch(tripped: bool = False) -> UnifiedKillSwitch:
    hooks = _BrokerHooks()
    ks = UnifiedKillSwitch(broker=hooks, mfa_verifier=_MfaVerifier())
    if tripped:
        # trip synchronously via internal state to avoid hitting the async path
        ks._state = KillSwitchState.TRIPPED  # type: ignore[attr-defined]
    return ks


class _FakeBroker(BrokerAdapter):
    name = "paper"

    def __init__(
        self,
        *,
        place_raises: BaseException | None = None,
        place_rejected_reason: str | None = None,
    ) -> None:
        self._place_raises = place_raises
        self._rejected_reason = place_rejected_reason
        self.place_calls: list[tuple[OrderIntent, str]] = []

    async def authenticate(self, creds) -> None:
        return None

    async def get_account(self) -> BrokerAccountSnapshot:
        raise NotImplementedError

    async def get_positions(self) -> list[BrokerPosition]:
        return []

    async def get_orders(self) -> list[BrokerOrder]:
        return []

    async def place_order(self, intent: OrderIntent, *, client_id: str) -> BrokerOrderAck:
        self.place_calls.append((intent, client_id))
        if self._place_raises is not None:
            raise self._place_raises
        if self._rejected_reason is not None:
            return BrokerOrderAck(
                intent_client_id=client_id,
                broker_order_id=f"rej-{client_id}",
                accepted=False,
                status="rejected",
                rejected_reason=self._rejected_reason,
            )
        return BrokerOrderAck(
            intent_client_id=client_id,
            broker_order_id=f"ok-{client_id}",
            accepted=True,
            status="filled",
        )

    async def cancel_order(self, broker_order_id: str) -> BrokerCancelAck:
        return BrokerCancelAck(broker_order_id=broker_order_id, cancelled=True)

    async def flatten_symbol(self, symbol: str) -> list[BrokerOrderAck]:
        return []

    async def subscribe_quotes(self, symbols, callback) -> None:
        return None

    async def disconnect(self) -> None:
        return None

    # placate lint for unused-symbol imports
    _ = (Quote, QuoteCallback)


@dataclass
class _FakeOrderRepo:
    created: list[dict] = field(default_factory=list)
    marked_working: list[UUID] = field(default_factory=list)
    marked_filled: list[UUID] = field(default_factory=list)
    marked_rejected: list[tuple[UUID, str]] = field(default_factory=list)

    async def create_from_intent(
        self, intent, *, broker, client_id=None, agent_decision_id=None, strategy_id=None
    ):
        order = type(
            "Ord",
            (),
            {
                "id": uuid4(),
                "client_id": client_id or "cli",
                "account_id": intent.account_id,
                "symbol": intent.symbol,
            },
        )()
        self.created.append({"id": order.id, "broker": broker, "client_id": client_id})
        return order

    async def mark_working(self, order_id, broker_order_id):
        self.marked_working.append(order_id)

    async def mark_filled(self, order_id):
        self.marked_filled.append(order_id)

    async def mark_rejected(self, order_id, reason):
        self.marked_rejected.append((order_id, reason))


@dataclass
class _FakeFillRepo:
    inserts: list[dict] = field(default_factory=list)

    async def insert(self, **kwargs):
        self.inserts.append(kwargs)
        return kwargs


@dataclass
class _FakeRiskRepo:
    logs: list[dict] = field(default_factory=list)

    async def log(self, **kwargs):
        rec = type("R", (), kwargs)()
        self.logs.append(kwargs)
        return rec


@dataclass
class _FakeAuditRepo:
    logs: list[dict] = field(default_factory=list)

    async def log(self, **kwargs):
        self.logs.append(kwargs)
        return kwargs


class _AlwaysApproveSim:
    """PreTradeSimulator double — approves everything."""

    def check(self, *, proposal, current_equity, today=None):
        v = type(
            "V",
            (),
            {
                "approved": True,
                "proposal": proposal,
                "projected_equity_on_stop": current_equity - Decimal("50"),
                "projected_risk_dollars": Decimal("50"),
                "tdd_breach_projected": False,
                "mll_breach_projected": False,
                "consistency_violation_projected": False,
                "vetoes": [],
            },
        )()
        return v


class _AlwaysVetoSim:
    def check(self, *, proposal, current_equity, today=None):
        v = type(
            "V",
            (),
            {
                "approved": False,
                "proposal": proposal,
                "projected_equity_on_stop": current_equity - Decimal("1900"),
                "projected_risk_dollars": Decimal("1900"),
                "tdd_breach_projected": True,
                "mll_breach_projected": False,
                "consistency_violation_projected": False,
                "vetoes": ["TDD breach projected"],
            },
        )()
        return v


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _intent(symbol: str = "MES") -> OrderIntent:
    return OrderIntent(
        run_id=uuid4(),
        account_id=uuid4(),
        symbol=symbol,
        direction="long",
        contracts=1,
        entry_price=Decimal("5000"),
        stop_ticks=8,
        take_profit_ticks=16,
        source="agent",
        emitted_at=datetime.now(timezone.utc),
    )


def _ctx(intent: OrderIntent) -> AccountContext:
    return AccountContext(
        account_id=intent.account_id,
        current_equity=Decimal("50000"),
        commission_per_contract=Decimal("1.20"),
    )


def _router(
    *,
    broker=None,
    kill_switch=None,
    news_blackout=None,
):
    return OrderRouter(
        broker=broker or _FakeBroker(),
        kill_switch=kill_switch or _make_kill_switch(),
        news_blackout=news_blackout or NewsBlackoutService(),
        order_repo=_FakeOrderRepo(),
        fill_repo=_FakeFillRepo(),
        risk_repo=_FakeRiskRepo(),
        audit_repo=_FakeAuditRepo(),
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestOrderRouter:
    async def test_kill_switch_trip_vetoes(self):
        r = _router(kill_switch=_make_kill_switch(tripped=True))
        intent = _intent()
        result = await r.route(intent, ctx=_ctx(intent), pre_trade=_AlwaysApproveSim())
        assert result.status == "vetoed"
        assert "kill_switch_tripped" in result.vetoes
        assert result.risk_event is not None
        assert result.order is None

    async def test_news_blackout_vetoes(self):
        from datetime import timedelta

        from risk.compliance.news_blackout import NewsEvent

        now = datetime.now(timezone.utc)
        bl = NewsBlackoutService(
            [
                NewsEvent(
                    kind="FOMC",
                    severity="high",
                    name="rate",
                    when_utc=now,
                    pre_minutes=15,
                    post_minutes=30,
                    symbols=(),
                )
            ]
        )
        r = _router(news_blackout=bl)
        intent = _intent()
        result = await r.route(
            intent,
            ctx=_ctx(intent),
            pre_trade=_AlwaysApproveSim(),
            now=now + timedelta(minutes=5),
        )
        assert result.status == "vetoed"
        assert any(v.startswith("news_blackout") for v in result.vetoes)

    async def test_pretrade_veto(self):
        r = _router()
        intent = _intent()
        result = await r.route(intent, ctx=_ctx(intent), pre_trade=_AlwaysVetoSim())
        assert result.status == "vetoed"
        assert "TDD breach projected" in result.vetoes

    async def test_happy_path_filled(self):
        broker = _FakeBroker()
        r = _router(broker=broker)
        intent = _intent()
        result = await r.route(intent, ctx=_ctx(intent), pre_trade=_AlwaysApproveSim())
        assert result.status == "approved_and_filled"
        assert result.ack is not None and result.ack.accepted
        assert len(broker.place_calls) == 1

    async def test_broker_rejects(self):
        broker = _FakeBroker(place_rejected_reason="margin exceeded")
        r = _router(broker=broker)
        intent = _intent()
        result = await r.route(intent, ctx=_ctx(intent), pre_trade=_AlwaysApproveSim())
        assert result.status == "approved_rejected_by_broker"
        assert "margin exceeded" in (result.vetoes[0] if result.vetoes else "")

    async def test_broker_raises(self):
        broker = _FakeBroker(place_raises=OrderRejected("bad symbol"))
        r = _router(broker=broker)
        intent = _intent()
        result = await r.route(intent, ctx=_ctx(intent), pre_trade=_AlwaysApproveSim())
        assert result.status == "approved_rejected_by_broker"
        assert "bad symbol" in (result.vetoes[0] if result.vetoes else "")

    async def test_approved_path_logs_risk_and_audit(self):
        audit = _FakeAuditRepo()
        risk = _FakeRiskRepo()
        r = OrderRouter(
            broker=_FakeBroker(),
            kill_switch=_make_kill_switch(),
            news_blackout=NewsBlackoutService(),
            order_repo=_FakeOrderRepo(),
            fill_repo=_FakeFillRepo(),
            risk_repo=risk,
            audit_repo=audit,
        )
        intent = _intent()
        result = await r.route(intent, ctx=_ctx(intent), pre_trade=_AlwaysApproveSim())
        assert result.approved
        # One risk event (approved) + one audit (order_placed)
        assert any(log["approved"] for log in risk.logs)
        assert any(log["action"] == "order_placed" for log in audit.logs)

    async def test_vetoed_path_logs_risk_and_audit(self):
        audit = _FakeAuditRepo()
        risk = _FakeRiskRepo()
        r = OrderRouter(
            broker=_FakeBroker(),
            kill_switch=_make_kill_switch(),
            news_blackout=NewsBlackoutService(),
            order_repo=_FakeOrderRepo(),
            fill_repo=_FakeFillRepo(),
            risk_repo=risk,
            audit_repo=audit,
        )
        intent = _intent()
        result = await r.route(intent, ctx=_ctx(intent), pre_trade=_AlwaysVetoSim())
        assert not result.approved
        assert any(not log["approved"] for log in risk.logs)
        assert any(log["action"] == "order_vetoed" for log in audit.logs)
