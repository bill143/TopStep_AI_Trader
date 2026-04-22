"""Async, production-hardened LLM router.

Extends the Step-3 sync ``LLMRouter`` with:
  * async ``acomplete()`` and ``acomplete_structured()``
  * exponential-backoff retry (3 attempts, jittered)
  * primary → fallback provider failover
  * token-budget enforcement per run (raises if exceeded)
  * structured-output parsing + Pydantic validation
  * PII-scrubbed audit logging via ``AuditEventRepository``

The sync router remains in ``llm_router.py`` so Step-3 tests keep passing.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol, TypeVar
from uuid import UUID

from pydantic import BaseModel, ValidationError


log = logging.getLogger(__name__)


T = TypeVar("T", bound=BaseModel)


class AsyncLLMClient(Protocol):
    name: str

    async def acomplete(
        self,
        *,
        system: str,
        user: str,
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> "LLMResponse": ...


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int


class LLMUnavailableError(RuntimeError):
    """All providers exhausted or token budget blew."""


class TokenBudgetExceeded(LLMUnavailableError):
    """The run's cumulative token use crossed the configured budget."""


class StructuredOutputError(RuntimeError):
    """The model response could not be parsed into the requested schema."""


@dataclass
class _Attempt:
    provider: str
    attempt_no: int
    succeeded: bool
    tokens_in: int = 0
    tokens_out: int = 0
    error: str | None = None
    took_ms: int = 0


@dataclass
class RunBudget:
    """Per-run token accumulator.

    The agent graph creates one RunBudget at ``graph.run()`` entry and passes
    it to every LLM call. Exceeding the budget raises ``TokenBudgetExceeded``
    before the next call is sent.
    """

    limit: int
    used_in: int = 0
    used_out: int = 0

    @property
    def used_total(self) -> int:
        return self.used_in + self.used_out

    def charge(self, *, input_tokens: int, output_tokens: int) -> None:
        self.used_in += int(input_tokens)
        self.used_out += int(output_tokens)

    def check_remaining(self) -> None:
        if self.used_total >= self.limit:
            raise TokenBudgetExceeded(
                f"token budget exhausted: used={self.used_total} >= limit={self.limit}"
            )


# --------------------------------------------------------------------------
# PII scrubber for audit logging
# --------------------------------------------------------------------------

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_KEY_RE = re.compile(r"(?i)(api[_-]?key|secret|token|authorization|password)\s*[:=]\s*\S+")
_BEARER_RE = re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]+")


def scrub_pii(text: str) -> str:
    """Best-effort scrub for audit logs. Not cryptographic — belt and braces."""
    if not text:
        return text
    out = _EMAIL_RE.sub("<email>", text)
    out = _KEY_RE.sub(r"\1=<redacted>", out)
    out = _BEARER_RE.sub("bearer <redacted>", out)
    return out


# --------------------------------------------------------------------------
# Hardened router
# --------------------------------------------------------------------------


class HardenedLLMRouter:
    """Async router with retry + failover + budget enforcement.

    Injected dependencies:

    * ``primary`` / ``fallback``: async clients (optional)
    * ``audit_logger``: async callable that writes an audit row; accepts the
      kwargs the repository's ``.log()`` method takes. May be None in tests.
    """

    MAX_RETRIES_PER_PROVIDER: int = 3
    BACKOFF_BASE_SECONDS: float = 0.5

    def __init__(
        self,
        *,
        primary: AsyncLLMClient | None,
        fallback: AsyncLLMClient | None = None,
        audit_logger=None,  # type: ignore[no-untyped-def]
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._audit = audit_logger
        self._last_attempts: list[_Attempt] = []

    @property
    def last_attempts(self) -> tuple[_Attempt, ...]:
        return tuple(self._last_attempts)

    async def acomplete(
        self,
        *,
        system: str,
        user: str,
        model: str,
        max_tokens: int = 1024,
        temperature: float = 0.2,
        budget: RunBudget | None = None,
        run_id: UUID | None = None,
        node_label: str = "unknown",
    ) -> LLMResponse:
        """Async text completion with retry + failover. Enforces budget if provided."""
        self._last_attempts.clear()
        if budget is not None:
            budget.check_remaining()

        for client in [c for c in (self._primary, self._fallback) if c is not None]:
            for attempt_no in range(1, self.MAX_RETRIES_PER_PROVIDER + 1):
                t0 = time.monotonic()
                try:
                    resp = await client.acomplete(
                        system=system,
                        user=user,
                        model=model,
                        max_tokens=max_tokens,
                        temperature=temperature,
                    )
                    took = int((time.monotonic() - t0) * 1000)
                    self._last_attempts.append(
                        _Attempt(
                            provider=client.name,
                            attempt_no=attempt_no,
                            succeeded=True,
                            tokens_in=resp.input_tokens,
                            tokens_out=resp.output_tokens,
                            took_ms=took,
                        )
                    )
                    if budget is not None:
                        budget.charge(
                            input_tokens=resp.input_tokens,
                            output_tokens=resp.output_tokens,
                        )
                    await self._audit_emit(
                        action="llm_call_ok",
                        run_id=run_id,
                        node_label=node_label,
                        system=system,
                        user=user,
                        text=resp.text,
                        provider=client.name,
                        model=model,
                        tokens_in=resp.input_tokens,
                        tokens_out=resp.output_tokens,
                        took_ms=took,
                    )
                    return resp
                except Exception as exc:  # noqa: BLE001 — intentionally broad
                    took = int((time.monotonic() - t0) * 1000)
                    err = str(exc)
                    self._last_attempts.append(
                        _Attempt(
                            provider=client.name,
                            attempt_no=attempt_no,
                            succeeded=False,
                            error=err,
                            took_ms=took,
                        )
                    )
                    log.warning(
                        "llm_hardened %s attempt=%d failed: %s",
                        client.name, attempt_no, err,
                    )
                    if attempt_no >= self.MAX_RETRIES_PER_PROVIDER:
                        break  # fall through to next provider
                    # exponential backoff with jitter
                    delay = self.BACKOFF_BASE_SECONDS * (2 ** (attempt_no - 1))
                    delay += random.uniform(0, delay * 0.25)
                    await asyncio.sleep(delay)

        tried = ", ".join(a.provider for a in self._last_attempts) or "none"
        await self._audit_emit(
            action="llm_call_failed",
            run_id=run_id,
            node_label=node_label,
            system=system,
            user=user,
            text=None,
            provider="all",
            model=model,
            tokens_in=0,
            tokens_out=0,
            took_ms=0,
            error=f"all providers exhausted ({tried})",
        )
        raise LLMUnavailableError(f"all LLM providers failed ({tried})")

    async def acomplete_structured(
        self,
        *,
        system: str,
        user: str,
        model: str,
        schema: type[T],
        max_tokens: int = 2048,
        temperature: float = 0.1,
        budget: RunBudget | None = None,
        run_id: UUID | None = None,
        node_label: str = "unknown",
    ) -> T:
        """Complete and parse into ``schema``. Raises ``StructuredOutputError`` on mismatch."""
        # Belt: append a schema reminder to the system prompt so the model knows
        # to emit JSON. Braces: parse the response as JSON and validate.
        system_with_schema = (
            f"{system}\n\nReturn a single valid JSON object matching this schema "
            f"(name: {schema.__name__}). Emit JSON only — no prose, no code fences."
        )
        resp = await self.acomplete(
            system=system_with_schema,
            user=user,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            budget=budget,
            run_id=run_id,
            node_label=node_label,
        )
        raw = resp.text.strip()
        # Strip common wrappers.
        if raw.startswith("```"):
            # code-fenced output
            raw = raw.strip("`")
            # tolerate ```json prefix
            if raw.lstrip().lower().startswith("json"):
                raw = raw.lstrip()[4:].lstrip()
            # chop trailing backticks if left
            if raw.endswith("```"):
                raw = raw[:-3]
        try:
            data: Any = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise StructuredOutputError(
                f"model returned non-JSON: {exc}; first 200 chars={raw[:200]!r}"
            ) from exc
        try:
            return schema.model_validate(data)
        except ValidationError as exc:
            raise StructuredOutputError(
                f"model JSON did not match schema {schema.__name__}: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Audit
    # ------------------------------------------------------------------

    async def _audit_emit(
        self,
        *,
        action: str,
        run_id: UUID | None,
        node_label: str,
        system: str,
        user: str,
        text: str | None,
        provider: str,
        model: str,
        tokens_in: int,
        tokens_out: int,
        took_ms: int,
        error: str | None = None,
    ) -> None:
        if self._audit is None:
            return
        try:
            await self._audit.log(  # type: ignore[attr-defined]
                action=action,
                object_kind="agent_node",
                object_id=node_label,
                reason=error,
                meta={
                    "run_id": str(run_id) if run_id else None,
                    "provider": provider,
                    "model": model,
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "took_ms": took_ms,
                    "system_excerpt": scrub_pii(system[:400]),
                    "user_excerpt": scrub_pii(user[:400]),
                    "response_excerpt": scrub_pii((text or "")[:400]),
                },
                occurred_at=datetime.now(timezone.utc),
            )
        except Exception:  # noqa: BLE001
            log.exception("llm_hardened audit emit raised")


__all__ = [
    "AsyncLLMClient",
    "HardenedLLMRouter",
    "LLMResponse",
    "LLMUnavailableError",
    "RunBudget",
    "StructuredOutputError",
    "TokenBudgetExceeded",
    "scrub_pii",
]


# Silence ruff about unused field import (used in dataclass default).
_ = field
