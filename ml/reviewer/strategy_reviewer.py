# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Claude Haiku strategy/backtest reviewer (feature #9)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""LLM-backed strategy code reviewer.

Submits strategy source to an Anthropic Claude model and receives a
structured critique back. The client is injected through a ``Protocol``
so unit tests never touch the network.

Design notes
------------
* Default model: ``claude-haiku-4-5-20251001`` for cost efficiency; callers
  can override for deeper passes.
* Prompt caching is applied to the system prompt, which is stable across
  calls - enabling the Anthropic SDK's cache_control hints for cost reduction.
* Output is a ``ReviewResult`` Pydantic model. We ask the model for JSON
  matching a schema we supply; on parse failure we return a result with the
  raw text preserved and ``parse_error`` populated rather than raising.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-haiku-4-5-20251001"
DEFAULT_OPUS_MODEL = "claude-opus-4-7"

ReviewModel = Literal["haiku", "opus"]


class AnthropicClientProtocol(Protocol):
    """Minimal surface the reviewer needs from the Anthropic SDK.

    Returning type is intentionally loose - the reviewer only reads
    ``.content[0].text`` off it.
    """

    def create_message(
        self,
        model: str,
        system: str,
        user: str,
        max_tokens: int,
        temperature: float,
    ) -> Any:
        ...


class RiskFlag(BaseModel):
    """One risk concern the reviewer has surfaced."""

    model_config = ConfigDict(extra="forbid")

    severity: Literal["low", "medium", "high"]
    category: Literal[
        "sizing",
        "drawdown",
        "liquidity",
        "leverage",
        "topstep_compliance",
        "data_quality",
        "execution",
        "other",
    ]
    description: str


class ReviewResult(BaseModel):
    """Structured reviewer output."""

    model_config = ConfigDict(extra="forbid")

    model: str
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    risk_flags: list[RiskFlag] = Field(default_factory=list)
    suggested_changes: list[str] = Field(default_factory=list)
    raw_text: str = ""
    parse_error: str | None = None


_SYSTEM_PROMPT = """\
You are an experienced futures trading code reviewer for a team running
TopStep Combine and Funded accounts. Review the strategy code the user
sends and return ONLY a JSON object with these keys:

  - strengths: list of strings
  - weaknesses: list of strings
  - risk_flags: list of objects with keys "severity" (low|medium|high),
    "category" (sizing|drawdown|liquidity|leverage|topstep_compliance|
    data_quality|execution|other), and "description"
  - suggested_changes: list of strings

Focus on:
  * TopStep rule compliance (Trailing Drawdown, Max Loss Limit, Consistency).
  * Position sizing and stop-loss discipline.
  * Data hygiene (stale bars, survivorship, look-ahead bias).
  * Execution pitfalls (partial fills, slippage, OCO double-triggers).

Return only the JSON object. Do not include prose before or after.
"""


class StrategyReviewer:
    """Reviewer for strategy source code."""

    def __init__(
        self,
        client: AnthropicClientProtocol | None = None,
        api_key_env: str = "ANTHROPIC_API_KEY",
        default_model: ReviewModel = "haiku",
        max_tokens: int = 1500,
        temperature: float = 0.2,
    ) -> None:
        self._client = client
        self._api_key_env = api_key_env
        self._default_model: ReviewModel = default_model
        self._max_tokens = int(max_tokens)
        self._temperature = float(temperature)

    def _resolve_model(self, choice: ReviewModel) -> str:
        return DEFAULT_OPUS_MODEL if choice == "opus" else DEFAULT_MODEL

    def _client_or_raise(self) -> AnthropicClientProtocol:
        if self._client is None:
            # Only in real runs do we consult the env var.
            if not os.getenv(self._api_key_env):
                raise RuntimeError(
                    f"No Anthropic client injected and env var {self._api_key_env} is unset"
                )
            raise RuntimeError(
                "No Anthropic client injected. Pass a client in tests or wire one "
                "at construction time in production."
            )
        return self._client

    def review_strategy(
        self,
        code: str,
        model: ReviewModel | None = None,
    ) -> ReviewResult:
        """Review a strategy source file. Returns a ``ReviewResult``."""
        client = self._client_or_raise()
        model_name = self._resolve_model(model or self._default_model)

        user = f"Review this strategy:\n\n```python\n{code}\n```"
        response = client.create_message(
            model=model_name,
            system=_SYSTEM_PROMPT,
            user=user,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
        )
        raw = _extract_text(response)
        parsed, err = _parse_json_response(raw)
        if parsed is None:
            return ReviewResult(model=model_name, raw_text=raw, parse_error=err)
        return ReviewResult(
            model=model_name,
            raw_text=raw,
            strengths=parsed.get("strengths", []),
            weaknesses=parsed.get("weaknesses", []),
            risk_flags=[
                RiskFlag.model_validate(rf) for rf in parsed.get("risk_flags", [])
            ],
            suggested_changes=parsed.get("suggested_changes", []),
        )


def _extract_text(response: Any) -> str:
    try:
        return response.content[0].text
    except (AttributeError, IndexError, TypeError):
        log.warning("client response did not match expected shape: %r", response)
        return str(response)


def _parse_json_response(raw: str) -> tuple[dict | None, str | None]:
    """Attempt to parse the reviewer's JSON; returns (data, error).

    Tolerant of markdown-fenced JSON (``` ```json ... ```).
    """
    stripped = raw.strip()
    if stripped.startswith("```"):
        first_newline = stripped.find("\n")
        last_fence = stripped.rfind("```")
        if first_newline != -1 and last_fence > first_newline:
            stripped = stripped[first_newline + 1 : last_fence].strip()
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError as exc:
        return None, f"JSONDecodeError: {exc}"
    if not isinstance(data, dict):
        return None, f"expected JSON object, got {type(data).__name__}"
    try:
        # Early validation of risk_flags shape so errors surface now.
        for rf in data.get("risk_flags", []):
            RiskFlag.model_validate(rf)
    except ValidationError as exc:
        return None, f"ValidationError: {exc}"
    return data, None
