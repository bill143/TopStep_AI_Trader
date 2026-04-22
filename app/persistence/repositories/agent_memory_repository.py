"""AgentMemoryRepository — pgvector similarity search."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.domain import AgentMemoryHit, AgentMemoryRecord
from app.persistence.models.agent_memory import EMBEDDING_DIMENSIONS, AgentMemory


def _to_record(m: AgentMemory) -> AgentMemoryRecord:
    return AgentMemoryRecord(
        id=m.id,
        account_id=m.account_id,
        source_decision_id=m.source_decision_id,
        symbol=m.symbol,
        memory_kind=m.memory_kind,
        summary=m.summary,
        embedding=list(m.embedding or []),
        meta=m.meta,
        observed_at=m.observed_at,
    )


class AgentMemoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def insert(
        self,
        *,
        account_id: UUID,
        source_decision_id: UUID | None,
        symbol: str,
        memory_kind: str,
        summary: str,
        embedding: list[float],
        meta: dict[str, Any] | None,
        observed_at: datetime,
    ) -> AgentMemoryRecord:
        if len(embedding) != EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"embedding length {len(embedding)} != expected {EMBEDDING_DIMENSIONS}"
            )
        m = AgentMemory(
            account_id=account_id,
            source_decision_id=source_decision_id,
            symbol=symbol,
            memory_kind=memory_kind,
            summary=summary,
            embedding=embedding,
            meta=meta,
            observed_at=observed_at,
        )
        self._s.add(m)
        await self._s.flush()
        await self._s.refresh(m)
        return _to_record(m)

    async def top_k_similar(
        self,
        *,
        account_id: UUID,
        symbol: str | None,
        query_embedding: list[float],
        k: int = 6,
    ) -> list[AgentMemoryHit]:
        """Return the k closest memory entries by cosine distance."""
        if len(query_embedding) != EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"query embedding length {len(query_embedding)} != {EMBEDDING_DIMENSIONS}"
            )

        distance = AgentMemory.embedding.cosine_distance(query_embedding)
        stmt = (
            select(AgentMemory, distance.label("distance"))
            .where(AgentMemory.account_id == account_id)
        )
        if symbol is not None:
            stmt = stmt.where(AgentMemory.symbol == symbol)
        stmt = stmt.order_by(distance).limit(k)
        result = await self._s.execute(stmt)
        hits: list[AgentMemoryHit] = []
        for row, dist in result.all():
            hits.append(AgentMemoryHit(record=_to_record(row), distance=float(dist)))
        return hits
