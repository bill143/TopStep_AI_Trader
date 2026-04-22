# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Claude Haiku strategy/backtest reviewer (feature #9)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""LLM-backed backtest-results reviewer.

Takes aggregated metrics + the top sweep rows (from the Max-Effort grid)
and asks the LLM for a verdict: are these results robust, over-fit, or
worth forwarding to paper trading?

Per the pattern spec, the backtest reviewer **always forces Haiku** - the
prompt is short and deterministic, so larger models would be money wasted.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ml.reviewer.strategy_reviewer import (
    DEFAULT_MODEL,
    AnthropicClientProtocol,
    ReviewResult,
    _extract_text,
    _parse_json_response,
)


class BacktestMetrics(BaseModel):
    """Key metrics for one backtest run that the reviewer will read."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    persona: str
    symbol: str
    timeframe_minutes: int
    total_pnl: Decimal
    max_drawdown: Decimal
    sharpe: Decimal | None = None
    win_rate: Decimal | None = None
    trade_count: int = Field(ge=0)


_SYSTEM_PROMPT = """\
You review futures backtest results for a TopStep trading team. Given the
metrics the user sends (JSON array of runs), respond with ONLY a JSON object
with these keys:

  - strengths: list of strings (what the results get right)
  - weaknesses: list of strings (pitfalls visible in the metrics)
  - risk_flags: list of {severity, category, description} objects
    (categories: sizing, drawdown, liquidity, leverage, topstep_compliance,
     data_quality, execution, other; severity: low|medium|high)
  - suggested_changes: list of strings (the top 3 actionable next steps)

Be ruthless about over-fitting: flag any result where a single persona or
symbol dominates the grid. Call out any run that would violate TopStep's
trailing drawdown or consistency rules.

Return only the JSON object. No prose outside it.
"""


class BacktestReviewer:
    """Forces Claude Haiku per pattern spec (cost-optimal for deterministic prompts)."""

    def __init__(
        self,
        client: AnthropicClientProtocol,
        max_tokens: int = 1500,
        temperature: float = 0.2,
    ) -> None:
        self._client = client
        self._max_tokens = int(max_tokens)
        self._temperature = float(temperature)

    def review_results(self, rows: list[BacktestMetrics]) -> ReviewResult:
        """Review a list of backtest rows; returns a structured ``ReviewResult``."""
        if not rows:
            raise ValueError("rows must not be empty")
        user_payload = "["
        user_payload += ",".join(r.model_dump_json() for r in rows)
        user_payload += "]"
        response = self._client.create_message(
            model=DEFAULT_MODEL,
            system=_SYSTEM_PROMPT,
            user=f"Review these backtest runs:\n\n{user_payload}",
            max_tokens=self._max_tokens,
            temperature=self._temperature,
        )
        raw = _extract_text(response)
        parsed, err = _parse_json_response(raw)
        if parsed is None:
            return ReviewResult(model=DEFAULT_MODEL, raw_text=raw, parse_error=err)
        return ReviewResult(
            model=DEFAULT_MODEL,
            raw_text=raw,
            strengths=parsed.get("strengths", []),
            weaknesses=parsed.get("weaknesses", []),
            risk_flags=[  # RiskFlag validation already ran during parse
                _rf_cast(rf) for rf in parsed.get("risk_flags", [])
            ],
            suggested_changes=parsed.get("suggested_changes", []),
        )


def _rf_cast(d: dict) -> Any:
    from ml.reviewer.strategy_reviewer import RiskFlag

    return RiskFlag.model_validate(d)
