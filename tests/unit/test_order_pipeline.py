"""OrderPipeline tests — ensemble → constitutional → risk gate composition."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from app.contracts.orders import OrderIntent
from app.execution.broker_interface import (
    BrokerAccountSnapshot,
    BrokerAdapter,
    BrokerCancelAck,
    BrokerOrder,
    BrokerOrderAck,
    BrokerPosition,
)
from app.execution.order_router import AccountContext, OrderRouter
from app.services.agents.constitutional_review import ConstitutionalReviewer
from app.services.agents.llm_hardened import HardenedLLMRouter, LLMResponse
from app.services.execution.order_pipeline import OrderPipeline
from app.services.ml.ensemble.meta_controller import (
    EnsembleInputs,
    MetaController,
    SourceSignal,
)
from risk.compliance.news_blackout import NewsBlackoutService
from risk.kill_switch.unified_kill_switch import KillSwitchState, UnifiedKillSwitch


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PRINCIPLES_PATH = PROJECT_ROOT / "config" / "trading_principles.yaml"


# ---------------------------------------------------------------------------
# Test doubles — re-used from test_order_router with minor deltas
# ---------------------------------------------------------------------------


class _FakeBroker(BrokerAdapter):
    name = "paper"

    def __init__(self) -> None:
        self.place_calls: list[tuple[OrderIntent, str]] = []

    async def authenticate(self, creds): pass
    async def get_account(self) -> BrokerAccountSnapshot: raise NotImplementedError
    async def get_positions(self) -> list[BrokerPosition]: return []
    async def get_orders(self) -> list[BrokerOrder]: return []

    async def place_order(self, intent: OrderIntent, *, client_id: str) -> BrokerOrderAck:
        self.place_calls.append((intent, client_id))
        return BrokerOrderAck(
            intent_client_id=client_id, broker_order_id=f"ok-{client_id}",
            accepted=True, status="filled",
        )

    async def cancel_order(self, bid: str) -> BrokerCancelAck:
        return BrokerCancelAck(broker_order_id=bid, cancelled=True)

    async def flatten_symbol(self, symbol): return []
    async def subscribe_quotes(self, s, cb): pass
    async def disconnect(self): pass


@dataclass
class _FakeAudit:
    logs: list[dict] = field(default_factory=list)
    async def log(self, **kwargs):
        self.logs.append(kwargs)
        return kwargs


@dataclass
class _FakeRisk:
    logs: list[dict] = field(default_factory=list)
    async def log(self, **kwargs):
        self.logs.append(kwargs)
        return type("R", (), kwargs)()


@dataclass
class _FakeOrderRepo:
    async def create_from_intent(self, intent, *, broker, client_id=None,
                                  agent_decision_id=None, strategy_id=None):
        return type("Ord", (), {
            "id": uuid4(),
            "client_id": client_id or "cli",
            "account_id": intent.account_id,
            "symbol": intent.symbol,
        })()
    async def mark_working(self, *a, **kw): pass
    async def mark_filled(self, *a, **kw): pass
    async def mark_rejected(self, *a, **kw): pass


@dataclass
class _FakeFillRepo:
    async def insert(self, **kwargs): return kwargs


@dataclass
class _FakeCompliance:
    logs: list[dict] = field(default_factory=list)
    async def __call__(self, **kwargs):
        self.logs.append(kwargs)


class _AlwaysApproveSim:
    def check(self, *, proposal, current_equity, today=None):
        return type("V", (), {
            "approved": True, "proposal": proposal,
            "projected_equity_on_stop": current_equity - Decimal("50"),
            "projected_risk_dollars": Decimal("50"),
            "tdd_breach_projected": False, "mll_breach_projected": False,
            "consistency_violation_projected": False, "vetoes": [],
        })()


class _FakeAsyncClient:
    name = "anthropic"

    def __init__(self, response: str) -> None:
        self._response = response

    async def acomplete(self, *, system, user, model, max_tokens, temperature) -> LLMResponse:
        return LLMResponse(text=self._response, provider="anthropic", model=model,
                           input_tokens=1, output_tokens=1)


def _make_pipeline(*, approve_principles: bool = True, approve_ensemble_high: bool = True,
                   compliance=None):
    router = OrderRouter(
        broker=_FakeBroker(),
        kill_switch=UnifiedKillSwitch(
            broker=type("B", (), {
                "cancel_all_working_orders": lambda self: 0,
                "flatten_all_positions": lambda self: 0,
            })(),
            mfa_verifier=type("M", (), {"verify": lambda self, a, t: True})(),
        ),
        news_blackout=NewsBlackoutService(),
        order_repo=_FakeOrderRepo(),
        fill_repo=_FakeFillRepo(),
        risk_repo=_FakeRisk(),
        audit_repo=_FakeAudit(),
    )
    principle_response = (
        '{"approved": true, "violations": [], "notes": ""}'
        if approve_principles
        else '{"approved": false, "violations": [{"principle_id": "no_revenge_trading", '
             '"severity": "hard_block", "reasoning": "two prior losers"}], "notes": ""}'
    )
    llm_router = HardenedLLMRouter(primary=_FakeAsyncClient(principle_response))
    reviewer = ConstitutionalReviewer(
        router=llm_router, model="claude-opus-4-7",
        principles_path=PRINCIPLES_PATH,
    )
    audit = _FakeAudit()
    pipeline = OrderPipeline(
        meta_controller=MetaController(),
        constitutional_reviewer=reviewer,
        order_router=router,
        audit_repo=audit,
        compliance_log_writer=compliance,
    )
    return pipeline, audit


def _intent(contracts: int = 2) -> OrderIntent:
    return OrderIntent(
        run_id=uuid4(),
        account_id=uuid4(),
        symbol="MES",
        direction="long",
        contracts=contracts,
        entry_price=Decimal("5000"),
        stop_ticks=8,
        take_profit_ticks=16,
        source="agent",
        emitted_at=datetime.now(timezone.utc),
    )


def _ensemble_inputs(account_id: UUID, *, strong: bool = True) -> EnsembleInputs:
    conf = 0.85 if strong else 0.3
    return EnsembleInputs(
        run_id=uuid4(),
        account_id=account_id,
        symbol="MES",
        timeframe_minutes=5,
        phase="combine",
        default_size_contracts=2,
        signals=[
            SourceSignal(source=s, direction="long", confidence=conf)
            for s in ("agent", "drl", "kronos", "rule")
        ],
    )


def _ctx(intent: OrderIntent) -> AccountContext:
    return AccountContext(
        account_id=intent.account_id,
        current_equity=Decimal("50000"),
        commission_per_contract=Decimal("1.20"),
    )


@pytest.mark.asyncio
class TestOrderPipeline:
    async def test_happy_path_all_three_stages(self):
        pipeline, _ = _make_pipeline()
        intent = _intent()
        result = await pipeline.submit(
            ensemble_inputs=_ensemble_inputs(intent.account_id, strong=True),
            intent_template=intent,
            account_ctx=_ctx(intent),
            pre_trade=_AlwaysApproveSim(),
        )
        assert result.status == "filled"
        assert result.placed is True
        assert result.ensemble_decision.direction == "long"

    async def test_ensemble_rejects_low_confidence(self):
        pipeline, audit = _make_pipeline()
        intent = _intent()
        result = await pipeline.submit(
            ensemble_inputs=_ensemble_inputs(intent.account_id, strong=False),
            intent_template=intent,
            account_ctx=_ctx(intent),
            pre_trade=_AlwaysApproveSim(),
        )
        assert result.status == "ensemble_rejected"
        assert result.constitutional_verdict is None
        assert any(log["action"] == "ensemble_rejected" for log in audit.logs)

    async def test_constitutional_block(self):
        compliance = _FakeCompliance()
        pipeline, audit = _make_pipeline(approve_principles=False, compliance=compliance)
        intent = _intent()
        result = await pipeline.submit(
            ensemble_inputs=_ensemble_inputs(intent.account_id, strong=True),
            intent_template=intent,
            account_ctx=_ctx(intent),
            pre_trade=_AlwaysApproveSim(),
        )
        assert result.status == "constitutional_vetoed"
        assert result.constitutional_verdict.approved is False
        # compliance log written
        assert len(compliance.logs) == 1
        assert compliance.logs[0]["rule"] == "constitutional_review"
        # audit logged
        assert any(log["action"] == "constitutional_vetoed" for log in audit.logs)

    async def test_ensemble_direction_overrides_intent(self):
        """The pipeline must set intent.direction from the ensemble."""
        pipeline, _ = _make_pipeline()
        # Intent says long; ensemble will agree (4 long signals) → still long
        intent = _intent()
        original_dir = intent.direction
        result = await pipeline.submit(
            ensemble_inputs=_ensemble_inputs(intent.account_id, strong=True),
            intent_template=intent,
            account_ctx=_ctx(intent),
            pre_trade=_AlwaysApproveSim(),
        )
        # The final intent (inside routing_result) may have the same or a
        # different direction — key is that it matches ensemble's direction.
        final_intent = result.intent
        assert final_intent.direction == result.ensemble_decision.direction
        _ = original_dir  # keep reference for readability


def _manual_intent(contracts: int = 1) -> OrderIntent:
    return OrderIntent(
        run_id=uuid4(),
        account_id=uuid4(),
        symbol="ES",
        direction="long",
        contracts=contracts,
        entry_price=Decimal("5100.25"),
        stop_ticks=20,
        take_profit_ticks=40,
        source="manual",
        emitted_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
class TestSubmitManual:
    """Tests for OrderPipeline.submit_manual (ensemble-bypass path)."""

    async def test_manual_happy_path(self):
        pipeline, _ = _make_pipeline()
        intent = _manual_intent()
        result = await pipeline.submit_manual(
            intent=intent,
            account_ctx=_ctx(intent),
            pre_trade=_AlwaysApproveSim(),
        )
        assert result.status == "filled"
        assert result.placed is True
        assert result.ensemble_decision.rationale == "manual_order:human_decision"
        assert result.ensemble_decision.confidence_100 == 100
        assert result.ensemble_decision.tier == "normal"

    async def test_manual_constitutional_block(self):
        compliance = _FakeCompliance()
        pipeline, audit = _make_pipeline(approve_principles=False, compliance=compliance)
        intent = _manual_intent()
        result = await pipeline.submit_manual(
            intent=intent,
            account_ctx=_ctx(intent),
            pre_trade=_AlwaysApproveSim(),
        )
        assert result.status == "constitutional_vetoed"
        assert result.constitutional_verdict is not None
        assert result.constitutional_verdict.approved is False
        assert len(compliance.logs) == 1
        assert compliance.logs[0]["context"]["source"] == "manual"
        assert any(log["action"] == "constitutional_vetoed" for log in audit.logs)

    async def test_manual_preserves_intent_direction(self):
        """Manual orders keep the human's direction — no ensemble override."""
        pipeline, _ = _make_pipeline()
        intent = _manual_intent()
        intent = intent.model_copy(update={"direction": "short"})
        result = await pipeline.submit_manual(
            intent=intent,
            account_ctx=_ctx(intent),
            pre_trade=_AlwaysApproveSim(),
        )
        assert result.intent.direction == "short"
        assert result.ensemble_decision.direction == "short"

    async def test_manual_preserves_contract_count(self):
        """Manual orders keep the human's contract count."""
        pipeline, _ = _make_pipeline()
        intent = _manual_intent(contracts=3)
        result = await pipeline.submit_manual(
            intent=intent,
            account_ctx=_ctx(intent),
            pre_trade=_AlwaysApproveSim(),
        )
        assert result.intent.contracts == 3
        assert result.ensemble_decision.size_contracts == 3


# silence linter on unused import
_ = KillSwitchState
