"""Embedding providers for agent_memory semantic search.

Two implementations:
* ``OpenAIEmbeddingProvider`` — production (``text-embedding-3-small``, 1536 dims)
* ``NullEmbeddingProvider`` — dev/test fallback; ``available=False``, retrieval
  returns empty, writes are skipped

Callers check ``provider.available`` before relying on similarity search.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


EMBEDDING_DIM = 1536


@runtime_checkable
class EmbeddingProvider(Protocol):
    @property
    def available(self) -> bool: ...
    async def embed(self, text: str) -> list[float]: ...


class NullEmbeddingProvider:
    """Fallback when no embeddings backend is configured.

    Retrieval queries return empty lists; writes to agent_memory should be
    skipped by the caller when ``available`` is False.
    """

    @property
    def available(self) -> bool:
        return False

    async def embed(self, text: str) -> list[float]:
        raise RuntimeError(
            "embeddings not available — configure OPENAI_API_KEY and bind "
            "OpenAIEmbeddingProvider, or skip memory retrieval."
        )


class OpenAIEmbeddingProvider:
    """Production provider. Uses ``openai`` async client."""

    DEFAULT_MODEL = "text-embedding-3-small"

    def __init__(self, api_key: str, *, model: str = DEFAULT_MODEL) -> None:
        if not api_key:
            raise ValueError("OpenAI API key is required")
        # Lazy import so the module loads even if `openai` isn't installed.
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(api_key=api_key)
        self._model = model

    @property
    def available(self) -> bool:
        return True

    async def embed(self, text: str) -> list[float]:
        resp = await self._client.embeddings.create(
            model=self._model,
            input=text[:8000],  # truncate defensively
        )
        vec = resp.data[0].embedding
        if len(vec) != EMBEDDING_DIM:
            raise RuntimeError(
                f"embedding length {len(vec)} != expected {EMBEDDING_DIM} "
                f"(model={self._model})"
            )
        return list(vec)
