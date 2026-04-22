"""Reflection service — post-trade self-critique that writes to agent_memory.

Called by the execution layer after a trade closes (TP hit, stop hit, manual
exit, EoD flatten). Runs a dedicated "post-mortem" prompt that answers:

    * Was the thesis correct?
    * What signal was missed?
    * What structural pattern would have caught this?

The resulting lesson is embedded and written to ``agent_memory`` with
``memory_kind='LESSON'`` so future runs can retrieve it via top-K cosine.
If no embedding provider is available, the write is skipped (no zero-vector
pollution of the index) and the service logs the skip.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.persistence.repositories.agent_memory_repository import AgentMemoryRepository
from app.services.agents.embeddings import EmbeddingProvider
from app.services.agents.llm_hardened import (
    HardenedLLMRouter,
    RunBudget,
    StructuredOutputError,
)


log = logging.getLogger(__name__)


REFLECTION_SYSTEM_PROMPT = """You are the Reflection Agent — a disciplined post-mortem reviewer.

For a closed trade, your job is to write a single structured lesson that the
trading system's memory index can retrieve on similar future setups.

Output discipline:

1. **Honest about outcome.** If the thesis failed, say why. If it succeeded
   for the wrong reasons, say so.
2. **Generalizable.** Write the lesson as a pattern, not as a narrative.
   Example weak lesson: "NQ rallied on Tuesday after FOMC." Strong lesson:
   "Long entries into post-FOMC drift have worked when the VIX term
   structure is in contango AND 20EMA > 50EMA; fail otherwise."
3. **Cite what would have caught the miss.** If the trade lost, which
   signal should have vetoed it? If it won, which signal confirmed it
   loudest?
4. **Structural, not vibes.** "Market seemed weak" → rewrite as "Breadth
   narrowed with NYSE TICK < -800 below VWAP."

Return a ReflectionLesson JSON object.
"""


class ReflectionLesson(BaseModel):
    model_config = ConfigDict(extra="forbid")

    was_thesis_correct: bool
    outcome_summary: str = Field(min_length=1, max_length=600)
    what_was_missed: str = Field(min_length=1, max_length=600)
    generalizable_pattern: str = Field(min_length=1, max_length=600)
    signals_that_would_have_caught_this: list[str] = Field(default_factory=list, max_length=5)
    confidence_in_lesson: float = Field(ge=0.0, le=1.0)


class TradeOutcome(BaseModel):
    """Input to the reflection service — what actually happened to the trade."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: UUID
    account_id: UUID
    symbol: str
    direction: str
    contracts: int
    entry_price: Decimal
    exit_price: Decimal
    exit_kind: str  # "stop_loss" | "take_profit" | "manual_exit" | "eod_flatten"
    realized_pnl: Decimal
    opened_at: datetime
    closed_at: datetime
    original_rationale: str
    context: dict[str, Any] = Field(default_factory=dict)


def _build_user_prompt(outcome: TradeOutcome) -> str:
    return (
        f"Symbol: {outcome.symbol}\n"
        f"Direction: {outcome.direction}  Contracts: {outcome.contracts}\n"
        f"Entry: {outcome.entry_price}  Exit: {outcome.exit_price}  "
        f"Exit kind: {outcome.exit_kind}\n"
        f"Realized P&L: {outcome.realized_pnl}\n"
        f"Opened: {outcome.opened_at.isoformat()}\n"
        f"Closed: {outcome.closed_at.isoformat()}\n"
        f"\nOriginal rationale:\n{outcome.original_rationale}\n"
        f"\nAdditional context:\n"
        + "\n".join(f"  {k}: {v}" for k, v in (outcome.context or {}).items())
        + "\n\nProduce ONE ReflectionLesson JSON object. No prose outside JSON."
    )


class ReflectionService:
    """Runs post-trade reflection + writes a LESSON entry to agent_memory."""

    def __init__(
        self,
        *,
        router: HardenedLLMRouter,
        model: str,
        embedding: EmbeddingProvider,
        memory_repo: AgentMemoryRepository,
        budget: RunBudget | None = None,
    ) -> None:
        self._router = router
        self._model = model
        self._embedding = embedding
        self._repo = memory_repo
        self._budget = budget

    async def reflect_on_closed_trade(
        self, outcome: TradeOutcome, *, source_decision_id: UUID | None = None
    ) -> ReflectionLesson | None:
        """Run the post-mortem and persist a LESSON entry. Returns the lesson or None on failure."""
        try:
            lesson = await self._router.acomplete_structured(
                system=REFLECTION_SYSTEM_PROMPT,
                user=_build_user_prompt(outcome),
                model=self._model,
                schema=ReflectionLesson,
                budget=self._budget,
                run_id=outcome.run_id,
                node_label="reflection",
            )
        except StructuredOutputError as exc:
            log.warning("reflection parse failed: %s", exc)
            return None

        summary = (
            f"[{outcome.symbol}] {lesson.generalizable_pattern}\n"
            f"- outcome: {lesson.outcome_summary}\n"
            f"- missed: {lesson.what_was_missed}\n"
            f"- watch-for: {'; '.join(lesson.signals_that_would_have_caught_this) or '(none)'}"
        )

        if not self._embedding.available:
            log.info(
                "reflection: embedding provider unavailable — lesson not persisted "
                "(run_id=%s). Configure OPENAI_API_KEY to enable.",
                outcome.run_id,
            )
            return lesson

        try:
            vec = await self._embedding.embed(summary)
        except Exception as exc:  # noqa: BLE001
            log.warning("reflection embed failed: %s — lesson not persisted", exc)
            return lesson

        await self._repo.insert(
            account_id=outcome.account_id,
            source_decision_id=source_decision_id,
            symbol=outcome.symbol,
            memory_kind="LESSON",
            summary=summary,
            embedding=vec,
            meta={
                "exit_kind": outcome.exit_kind,
                "realized_pnl": str(outcome.realized_pnl),
                "was_thesis_correct": lesson.was_thesis_correct,
                "confidence": lesson.confidence_in_lesson,
            },
            observed_at=datetime.now(timezone.utc),
        )
        return lesson
