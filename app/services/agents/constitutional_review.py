"""Constitutional Review agent — pre-execution principle check.

Every OrderIntent passes through this agent before reaching the TopStep risk
gate. The agent reads ``config/trading_principles.yaml`` and asks an LLM:

    Does this trade, in the current context, violate any principle?
    If yes, which principle(s) — cite by id — and what is the reasoning?

Violations produce a ``ConstitutionalVerdict`` with ``approved=False``, and the
order path's caller is responsible for:
  1. Writing a row to ``topstep_compliance_log`` (rule=`constitutional_review`)
  2. Surfacing the verdict in the ``/risk`` UI compliance log
  3. NOT submitting the order
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.contracts.orders import OrderIntent
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    RunBudget,
    StructuredOutputError,
)


log = logging.getLogger(__name__)


# --------------------------------------------------------------------------
# Principle data structures
# --------------------------------------------------------------------------


class Principle(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1, max_length=64)
    rule: str = Field(min_length=1, max_length=2000)
    category: str = Field(min_length=1, max_length=32)
    severity: Literal["hard_block", "soft_block"]
    soft_block_note: str | None = None


def load_principles(path: str | Path) -> tuple[Principle, ...]:
    """Load YAML file into a tuple of Principle records."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"trading_principles.yaml not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    items = raw.get("principles", []) or []
    return tuple(Principle.model_validate(item) for item in items)


# --------------------------------------------------------------------------
# LLM schema
# --------------------------------------------------------------------------


class PrincipleViolation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    principle_id: str
    severity: Literal["hard_block", "soft_block"]
    reasoning: str = Field(min_length=1, max_length=800)


class ConstitutionalVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool
    violations: list[PrincipleViolation] = Field(default_factory=list)
    notes: str = Field(default="", max_length=800)


SYSTEM_PROMPT = """You are the Constitutional Reviewer — the final principle-based check before an order reaches the TopStep risk gate.

You will be given:
  * The principles (each has id, rule text, category, severity)
  * The proposed OrderIntent (symbol, direction, contracts, entry_price, stop_ticks, tp_ticks)
  * Current context (account equity, open positions, today's closed trades, current UTC time, news blackout state, trader's original rationale)

Your task: for each principle, decide whether the proposed order violates it. Produce a ConstitutionalVerdict.

Discipline:

1. **Cite the principle ID.** Every violation must reference an existing principle id verbatim. Do not invent principles.
2. **Severity matters.**
   - "hard_block" principle violated → approved=false, include the violation.
   - "soft_block" principle violated → approved=false, include the violation, and the severity=soft_block is faithfully preserved in your output.
   - No violations → approved=true with empty violations.
3. **Ground reasoning in the supplied context.** If the context doesn't say whether a position exists, don't assume it does. If data is missing, say so in `notes` and do not block on that basis.
4. **One principle, one violation entry.** Do not duplicate.
5. **No suggestions, just verdicts.** Your job is to rule, not to propose alternate trades.

Return ONE ConstitutionalVerdict JSON object.
"""


def _build_user_prompt(
    *,
    intent: OrderIntent,
    principles: tuple[Principle, ...],
    context: dict[str, Any],
) -> str:
    lines = ["Principles:"]
    for p in principles:
        lines.append(f"  - id={p.id}  severity={p.severity}  category={p.category}")
        lines.append(f"    rule: {p.rule.strip()}")
    lines.append("")
    lines.append("Proposed OrderIntent:")
    lines.append(f"  symbol: {intent.symbol}")
    lines.append(f"  direction: {intent.direction}")
    lines.append(f"  contracts: {intent.contracts}")
    lines.append(f"  entry_price: {intent.entry_price}")
    lines.append(f"  stop_ticks: {intent.stop_ticks}")
    lines.append(f"  take_profit_ticks: {intent.take_profit_ticks}")
    lines.append(f"  source: {intent.source}")
    lines.append(f"  emitted_at: {intent.emitted_at.isoformat()}")
    lines.append("")
    lines.append("Context:")
    for k, v in (context or {}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append(
        "Produce ONE ConstitutionalVerdict JSON object matching the schema. "
        "Do not include prose outside JSON."
    )
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Reviewer
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ReviewRecord:
    intent: OrderIntent
    verdict: ConstitutionalVerdict
    evaluated_at: datetime


class ConstitutionalReviewer:
    """Runs the principle check and returns a verdict.

    Uses a conservative default on LLM parse failure: **block** with a
    synthetic violation citing ``llm_parse_failure``. The upstream pipeline
    treats this as a hard_block. The calling layer is responsible for
    persisting the compliance log entry.
    """

    def __init__(
        self,
        *,
        router: HardenedLLMRouter,
        model: str,
        principles_path: str | Path,
        budget: RunBudget | None = None,
    ) -> None:
        self._router = router
        self._model = model
        self._principles = load_principles(principles_path)
        self._budget = budget

    @property
    def principles(self) -> tuple[Principle, ...]:
        return self._principles

    async def review(
        self,
        intent: OrderIntent,
        *,
        context: dict[str, Any] | None = None,
    ) -> ReviewRecord:
        ctx = context or {}
        try:
            verdict = await self._router.acomplete_structured(
                system=SYSTEM_PROMPT,
                user=_build_user_prompt(
                    intent=intent, principles=self._principles, context=ctx
                ),
                model=self._model,
                schema=ConstitutionalVerdict,
                budget=self._budget,
                run_id=intent.run_id,
                node_label="constitutional_review",
            )
        except StructuredOutputError as exc:
            log.warning("constitutional_review: parse failed: %s", exc)
            verdict = ConstitutionalVerdict(
                approved=False,
                violations=[
                    PrincipleViolation(
                        principle_id="llm_parse_failure",
                        severity="hard_block",
                        reasoning=(
                            "Constitutional reviewer LLM produced a non-schema response. "
                            "Blocking conservatively."
                        ),
                    )
                ],
                notes=f"parser error: {exc}",
            )

        return ReviewRecord(
            intent=intent,
            verdict=verdict,
            evaluated_at=datetime.now(timezone.utc),
        )
