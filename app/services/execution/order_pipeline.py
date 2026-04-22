"""OrderPipeline — the mission-required pre-execution chain.

Every order path (strategy / agent / manual / ensemble) runs through this
pipeline before reaching the broker. Stages in order:

    1. Ensemble meta-controller fusion
       - combines agent / DRL / Kronos / rule signals into one direction +
         confidence tier + recommended size
       - if tier=='reject' (confidence_100 < 60) → stop here
    2. Constitutional review
       - LLM checks intent against trading_principles.yaml
       - any hard_block OR soft_block violation → stop here, write a
         compliance log row, audit-log the block
    3. TopStep risk gate (OrderRouter)
       - kill-switch / news-blackout / pre-trade TDD/MLL/consistency
       - approved → broker.place_order
       - all verdicts + audit rows already handled by OrderRouter

Only orders that clear all three stages reach the broker.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from app.contracts.orders import OrderIntent
from app.execution.order_router import AccountContext, OrderRouter, RoutingResult
from app.persistence.repositories.audit_event_repository import AuditEventRepository
from app.services.agents.constitutional_review import (
    ConstitutionalReviewer,
    ConstitutionalVerdict,
)
from app.services.ml.ensemble.meta_controller import (
    EnsembleDecision,
    EnsembleInputs,
    MetaController,
)
from app.core.pre_trade_simulator import PreTradeSimulator


log = logging.getLogger(__name__)


PipelineStatus = Literal[
    "filled",
    "risk_vetoed",
    "broker_rejected",
    "constitutional_vetoed",
    "ensemble_rejected",
]


@dataclass(frozen=True)
class PipelineResult:
    status: PipelineStatus
    intent: OrderIntent
    ensemble_decision: EnsembleDecision
    constitutional_verdict: ConstitutionalVerdict | None
    routing_result: RoutingResult | None
    vetoes: list[str]

    @property
    def placed(self) -> bool:
        return self.status == "filled"


class OrderPipeline:
    """Composes ensemble → constitutional → risk gate → broker."""

    def __init__(
        self,
        *,
        meta_controller: MetaController,
        constitutional_reviewer: ConstitutionalReviewer,
        order_router: OrderRouter,
        audit_repo: AuditEventRepository,
        compliance_log_writer=None,  # type: ignore[no-untyped-def]
    ) -> None:
        """
        ``compliance_log_writer``: optional async callable
            ``(account_id, rule, passed, reason, context, evaluated_at) -> None``
            used to record constitutional blocks against
            ``topstep_compliance_log``. If None, blocks are still audited but
            not appended to the compliance ledger.
        """
        self._meta = meta_controller
        self._reviewer = constitutional_reviewer
        self._router = order_router
        self._audit = audit_repo
        self._compliance = compliance_log_writer

    async def submit(
        self,
        *,
        ensemble_inputs: EnsembleInputs,
        intent_template: OrderIntent,
        account_ctx: AccountContext,
        pre_trade: PreTradeSimulator,
        constitutional_context: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> PipelineResult:
        """Run the three-stage pipeline. Returns a PipelineResult."""
        now = now or datetime.now(timezone.utc)

        # --- Stage 1: ensemble fusion ---------------------------------
        ensemble = self._meta.fuse(ensemble_inputs)

        if ensemble.tier == "reject" or ensemble.direction == "hold" or ensemble.size_contracts == 0:
            await self._audit.log(
                action="ensemble_rejected",
                actor_user_id=account_ctx.actor_user_id,
                object_kind="order_intent",
                object_id=None,
                reason=ensemble.rationale,
                meta={
                    "confidence_100": ensemble.confidence_100,
                    "tier": ensemble.tier,
                    "direction": ensemble.direction,
                    "source_votes": ensemble.source_votes,
                },
                occurred_at=now,
            )
            return PipelineResult(
                status="ensemble_rejected",
                intent=intent_template,
                ensemble_decision=ensemble,
                constitutional_verdict=None,
                routing_result=None,
                vetoes=[f"ensemble_rejected:tier={ensemble.tier}:confidence={ensemble.confidence_100}"],
            )

        # Build the real OrderIntent with ensemble's direction + size.
        intent = _apply_ensemble_to_intent(intent_template, ensemble)

        # --- Stage 2: constitutional review ---------------------------
        review = await self._reviewer.review(
            intent, context=constitutional_context or {}
        )
        if not review.verdict.approved:
            vetoes = [
                f"constitutional:{v.principle_id}:{v.severity}"
                for v in review.verdict.violations
            ]
            if self._compliance is not None:
                try:
                    await self._compliance(
                        account_id=account_ctx.account_id,
                        rule="constitutional_review",
                        passed=False,
                        reason="; ".join(
                            f"{v.principle_id}[{v.severity}]: {v.reasoning}"
                            for v in review.verdict.violations
                        )[:510],
                        context={
                            "symbol": intent.symbol,
                            "direction": intent.direction,
                            "contracts": intent.contracts,
                            "violations": [v.model_dump() for v in review.verdict.violations],
                            "notes": review.verdict.notes,
                        },
                        evaluated_at=now,
                    )
                except Exception:  # noqa: BLE001
                    log.exception("compliance_log_writer raised during constitutional block")
            await self._audit.log(
                action="constitutional_vetoed",
                actor_user_id=account_ctx.actor_user_id,
                object_kind="order_intent",
                object_id=None,
                reason="; ".join(vetoes),
                meta={
                    "symbol": intent.symbol,
                    "direction": intent.direction,
                    "contracts": intent.contracts,
                    "violations": [v.model_dump() for v in review.verdict.violations],
                    "notes": review.verdict.notes,
                },
                occurred_at=now,
            )
            return PipelineResult(
                status="constitutional_vetoed",
                intent=intent,
                ensemble_decision=ensemble,
                constitutional_verdict=review.verdict,
                routing_result=None,
                vetoes=vetoes,
            )

        # --- Stage 3: TopStep risk gate + broker -----------------------
        routing = await self._router.route(
            intent, ctx=account_ctx, pre_trade=pre_trade, now=now
        )

        if routing.status == "vetoed":
            return PipelineResult(
                status="risk_vetoed",
                intent=intent,
                ensemble_decision=ensemble,
                constitutional_verdict=review.verdict,
                routing_result=routing,
                vetoes=list(routing.vetoes),
            )
        if routing.status == "approved_rejected_by_broker":
            return PipelineResult(
                status="broker_rejected",
                intent=intent,
                ensemble_decision=ensemble,
                constitutional_verdict=review.verdict,
                routing_result=routing,
                vetoes=list(routing.vetoes),
            )
        return PipelineResult(
            status="filled",
            intent=intent,
            ensemble_decision=ensemble,
            constitutional_verdict=review.verdict,
            routing_result=routing,
            vetoes=[],
        )


    async def submit_manual(
        self,
        *,
        intent: OrderIntent,
        account_ctx: AccountContext,
        pre_trade: PreTradeSimulator,
        constitutional_context: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> PipelineResult:
        """Manual order path: skip ensemble fusion, run constitutional + risk.

        Manual orders are placed by a human operator — the ensemble stage is
        bypassed because the human IS the decision-maker. Constitutional review
        and TopStep risk gate still apply.
        """
        now = now or datetime.now(timezone.utc)

        # Synthetic ensemble decision — manual bypass
        manual_ensemble = EnsembleDecision(
            run_id=intent.run_id,
            account_id=intent.account_id,
            symbol=intent.symbol,
            direction=intent.direction,
            confidence_100=100,
            tier="normal",
            size_contracts=intent.contracts,
            rationale="manual_order:human_decision",
            source_votes={"manual": {"direction": intent.direction, "confidence": 1.0}},
            emitted_at=now,
        )

        # --- Stage 2: constitutional review ---------------------------
        review = await self._reviewer.review(
            intent, context=constitutional_context or {}
        )
        if not review.verdict.approved:
            vetoes = [
                f"constitutional:{v.principle_id}:{v.severity}"
                for v in review.verdict.violations
            ]
            if self._compliance is not None:
                try:
                    await self._compliance(
                        account_id=account_ctx.account_id,
                        rule="constitutional_review",
                        passed=False,
                        reason="; ".join(
                            f"{v.principle_id}[{v.severity}]: {v.reasoning}"
                            for v in review.verdict.violations
                        )[:510],
                        context={
                            "symbol": intent.symbol,
                            "direction": intent.direction,
                            "contracts": intent.contracts,
                            "violations": [v.model_dump() for v in review.verdict.violations],
                            "notes": review.verdict.notes,
                            "source": "manual",
                        },
                        evaluated_at=now,
                    )
                except Exception:  # noqa: BLE001
                    log.exception("compliance_log_writer raised during manual constitutional block")
            await self._audit.log(
                action="constitutional_vetoed",
                actor_user_id=account_ctx.actor_user_id,
                object_kind="order_intent",
                object_id=None,
                reason="; ".join(vetoes),
                meta={
                    "symbol": intent.symbol,
                    "direction": intent.direction,
                    "contracts": intent.contracts,
                    "source": "manual",
                    "violations": [v.model_dump() for v in review.verdict.violations],
                },
                occurred_at=now,
            )
            return PipelineResult(
                status="constitutional_vetoed",
                intent=intent,
                ensemble_decision=manual_ensemble,
                constitutional_verdict=review.verdict,
                routing_result=None,
                vetoes=vetoes,
            )

        # --- Stage 3: TopStep risk gate + broker -----------------------
        routing = await self._router.route(
            intent, ctx=account_ctx, pre_trade=pre_trade, now=now
        )

        if routing.status == "vetoed":
            return PipelineResult(
                status="risk_vetoed",
                intent=intent,
                ensemble_decision=manual_ensemble,
                constitutional_verdict=review.verdict,
                routing_result=routing,
                vetoes=list(routing.vetoes),
            )
        if routing.status == "approved_rejected_by_broker":
            return PipelineResult(
                status="broker_rejected",
                intent=intent,
                ensemble_decision=manual_ensemble,
                constitutional_verdict=review.verdict,
                routing_result=routing,
                vetoes=list(routing.vetoes),
            )
        return PipelineResult(
            status="filled",
            intent=intent,
            ensemble_decision=manual_ensemble,
            constitutional_verdict=review.verdict,
            routing_result=routing,
            vetoes=[],
        )


def _apply_ensemble_to_intent(
    template: OrderIntent, ensemble: EnsembleDecision
) -> OrderIntent:
    """Return a new OrderIntent with direction + size reset from the ensemble.

    Other fields (entry_price, stop_ticks, take_profit_ticks, symbol, etc.)
    come from the caller's template (the trader / agent graph produced them).
    """
    assert ensemble.direction in ("long", "short"), "ensemble must commit a side"
    return template.model_copy(
        update={
            "direction": ensemble.direction,
            "contracts": int(ensemble.size_contracts),
        }
    )


# silence linter on imports used for type refs
_ = (UUID, Decimal)
