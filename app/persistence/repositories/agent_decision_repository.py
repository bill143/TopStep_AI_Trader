"""AgentDecisionRepository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.agents import AgentDecision
from app.persistence.domain import AgentDecisionRecord
from app.persistence.models.agent_decision import AgentDecisionModel


def _to_record(d: AgentDecisionModel) -> AgentDecisionRecord:
    return AgentDecisionRecord(
        id=d.id,
        run_id=d.run_id,
        account_id=d.account_id,
        symbol=d.symbol,
        direction=d.direction,  # type: ignore[arg-type]
        confidence=d.confidence,
        target_size_contracts=d.target_size_contracts,
        rationale=d.rationale,
        risk_flags=list(d.risk_flags or []),
        timeframe_minutes=d.timeframe_minutes,
        debate_transcript_id=d.debate_transcript_id,
        source_weights=d.source_weights,
        token_usage=d.token_usage,
        emitted_at=d.emitted_at,
    )


class AgentDecisionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def persist(
        self,
        decision: AgentDecision,
        *,
        source_weights: dict | None = None,
        token_usage: int = 0,
    ) -> AgentDecisionRecord:
        row = AgentDecisionModel(
            run_id=decision.run_id,
            account_id=decision.account_id,
            symbol=decision.symbol,
            direction=decision.direction,
            confidence=decision.confidence,
            target_size_contracts=decision.target_size_contracts,
            rationale=decision.rationale,
            risk_flags=list(decision.risk_flags),
            timeframe_minutes=decision.timeframe_minutes,
            debate_transcript_id=decision.debate_transcript_id,
            source_weights=source_weights,
            token_usage=token_usage,
            emitted_at=decision.emitted_at,
        )
        self._s.add(row)
        await self._s.flush()
        await self._s.refresh(row)
        return _to_record(row)

    async def get_by_id(self, decision_id: UUID) -> AgentDecisionRecord | None:
        result = await self._s.execute(
            select(AgentDecisionModel).where(AgentDecisionModel.id == decision_id)
        )
        r = result.scalar_one_or_none()
        return _to_record(r) if r else None

    async def list_recent_for_account(
        self, account_id: UUID, limit: int = 50
    ) -> list[AgentDecisionRecord]:
        result = await self._s.execute(
            select(AgentDecisionModel)
            .where(AgentDecisionModel.account_id == account_id)
            .order_by(AgentDecisionModel.emitted_at.desc())
            .limit(limit)
        )
        return [_to_record(r) for r in result.scalars().all()]
