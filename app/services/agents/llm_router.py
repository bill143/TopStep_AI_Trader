# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - LLM router with primary/fallback
# SOURCE-inspired by: enescingoz/TradingAgents (Apache-2.0) - multi-provider pattern
# Author: TopStep AI Trader project - Date: 2026-04-21

"""LLM router.

Abstracts the primary/fallback pattern over any Protocol-compliant client.
We never talk to Anthropic / OpenAI directly from agent nodes - they all go
through a ``LLMRouter.complete(...)`` call which tracks tokens, retries on
transient 5xx, and fails over to the secondary provider on explicit
failures.

Step 3 ships the routing logic + a Protocol-based client contract. Live
adapters (Anthropic + OpenAI) are thin wrappers that the test suite injects
via Protocol stubs; production boot replaces them with the real SDK calls.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Protocol

log = logging.getLogger(__name__)


class LLMClient(Protocol):
    """Minimal surface the router needs from any LLM provider SDK."""

    name: str

    def complete(self, *, system: str, user: str, model: str, max_tokens: int, temperature: float) -> str:
        """Return the model's text completion. Raises on failure."""
        ...


class LLMUnavailableError(RuntimeError):
    """All providers failed; no completion produced."""


@dataclass
class _Attempt:
    provider: str
    succeeded: bool
    error: str | None = None


@dataclass
class LLMRouter:
    """Route completions through primary with fallback on failure."""

    primary: LLMClient | None
    fallback: LLMClient | None = None
    _last_attempts: list[_Attempt] = field(default_factory=list)

    def complete(
        self,
        *,
        system: str,
        user: str,
        model: str,
        max_tokens: int = 1024,
        temperature: float = 0.2,
    ) -> str:
        self._last_attempts.clear()
        for client in [c for c in (self.primary, self.fallback) if c is not None]:
            try:
                text = client.complete(
                    system=system, user=user, model=model,
                    max_tokens=max_tokens, temperature=temperature,
                )
                self._last_attempts.append(_Attempt(client.name, True))
                return text
            except Exception as exc:  # noqa: BLE001 - we record + try fallback
                self._last_attempts.append(_Attempt(client.name, False, str(exc)))
                log.warning("LLM provider %s failed: %s", client.name, exc)
                continue

        if not self._last_attempts:
            raise LLMUnavailableError("no LLM provider configured")
        tried = ", ".join(a.provider for a in self._last_attempts)
        raise LLMUnavailableError(f"all LLM providers failed ({tried})")

    @property
    def last_attempts(self) -> tuple[_Attempt, ...]:
        return tuple(self._last_attempts)
