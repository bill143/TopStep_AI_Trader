"""Top-K memory retrieval for the agent graph.

On every new graph run, build a query string from (symbol + timeframe +
market-analyst summary if available), embed it, and look up the top-K closest
``agent_memory`` rows for the account. Puts them on
``state.features['memory_hits']`` so analysts/researchers/trader can cite them.

If no embedding provider is configured, retrieval is a no-op (empty list).
"""

from __future__ import annotations

import logging
from uuid import UUID

from app.persistence.domain import AgentMemoryHit
from app.persistence.repositories.agent_memory_repository import AgentMemoryRepository
from app.services.agents.embeddings import EmbeddingProvider


log = logging.getLogger(__name__)


class MemoryRetriever:
    """Retrieves relevant past memories for the current graph state."""

    def __init__(
        self,
        *,
        memory_repo: AgentMemoryRepository,
        embedding_provider: EmbeddingProvider,
        top_k: int = 5,
    ) -> None:
        self._repo = memory_repo
        self._emb = embedding_provider
        self._k = int(top_k)

    async def retrieve(
        self,
        *,
        account_id: UUID,
        symbol: str,
        query_text: str,
    ) -> list[AgentMemoryHit]:
        """Return up to ``top_k`` nearest memory hits. Empty if no embeddings."""
        if not self._emb.available:
            return []
        try:
            vec = await self._emb.embed(query_text)
        except Exception as exc:  # noqa: BLE001
            log.warning("memory_retriever: embed() failed: %s", exc)
            return []

        try:
            return await self._repo.top_k_similar(
                account_id=account_id,
                symbol=symbol,
                query_embedding=vec,
                k=self._k,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("memory_retriever: similarity search failed: %s", exc)
            return []
