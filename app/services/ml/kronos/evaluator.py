"""KronosEvaluator — post-hoc accuracy tracking.

Compares Kronos predictions to actual outcomes when the next N bars arrive.
Records results in the ``kronos_predictions`` table for rolling accuracy
metrics.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import uuid4

from app.contracts.ml import KronosMetricsResponse, KronosPrediction

log = logging.getLogger(__name__)


class KronosEvaluator:
    """Tracks Kronos prediction accuracy over time.

    Two-phase workflow:
    1. ``record_prediction()`` — called when a forecast is made.
    2. ``evaluate()`` — called when actual bars arrive, fills in the outcome.

    When no DB session is available (tests, offline), operates in memory.
    """

    def __init__(self, session_factory: Any = None) -> None:
        self._session_factory = session_factory
        # In-memory fallback for testing.
        self._records: list[dict[str, Any]] = []

    async def record_prediction(
        self,
        symbol: str,
        timeframe: str,
        horizon: str,
        prediction: KronosPrediction,
    ) -> str:
        """Record a prediction for later evaluation. Returns the prediction ID."""
        pred_id = str(uuid4())
        record = {
            "id": pred_id,
            "symbol": symbol,
            "timeframe": timeframe,
            "horizon": horizon,
            "predicted_direction": prediction.direction,
            "actual_direction": None,
            "accurate": None,
            "predicted_at": prediction.generated_at or datetime.now(timezone.utc),
            "evaluated_at": None,
        }

        if self._session_factory is not None:
            try:
                await self._persist_record(record)
            except Exception:
                log.warning("Failed to persist prediction record", exc_info=True)
                self._records.append(record)
        else:
            self._records.append(record)

        return pred_id

    async def evaluate(
        self,
        prediction_id: str,
        actual_close: float,
        original_close: float,
    ) -> bool | None:
        """Evaluate a prediction against the actual outcome.

        Args:
            prediction_id: The ID returned by record_prediction().
            actual_close: The actual close price after the horizon elapsed.
            original_close: The close price at prediction time.

        Returns:
            True if accurate, False if not, None if prediction not found.
        """
        delta = actual_close - original_close
        if abs(delta) / (original_close + 1e-9) < 0.0005:
            actual_direction = "flat"
        elif delta > 0:
            actual_direction = "up"
        else:
            actual_direction = "down"

        # Try DB first, then fall back to in-memory.
        if self._session_factory is not None:
            try:
                return await self._evaluate_db(
                    prediction_id, actual_direction
                )
            except Exception:
                log.warning("DB evaluate failed, trying in-memory", exc_info=True)

        return self._evaluate_memory(prediction_id, actual_direction)

    def _evaluate_memory(
        self, prediction_id: str, actual_direction: str
    ) -> bool | None:
        for rec in self._records:
            if rec["id"] == prediction_id:
                accurate = rec["predicted_direction"] == actual_direction
                rec["actual_direction"] = actual_direction
                rec["accurate"] = accurate
                rec["evaluated_at"] = datetime.now(timezone.utc)
                return accurate
        return None

    async def get_metrics(
        self,
        symbol: str | None = None,
        timeframe: str | None = None,
        horizon: str | None = None,
    ) -> list[KronosMetricsResponse]:
        """Get rolling accuracy metrics, optionally filtered."""
        if self._session_factory is not None:
            try:
                return await self._metrics_from_db(symbol, timeframe, horizon)
            except Exception:
                log.warning("DB metrics failed, using in-memory", exc_info=True)

        return self._metrics_from_memory(symbol, timeframe, horizon)

    def _metrics_from_memory(
        self,
        symbol: str | None,
        timeframe: str | None,
        horizon: str | None,
    ) -> list[KronosMetricsResponse]:
        evaluated = [
            r for r in self._records
            if r["accurate"] is not None
            and (symbol is None or r["symbol"] == symbol)
            and (timeframe is None or r["timeframe"] == timeframe)
            and (horizon is None or r["horizon"] == horizon)
        ]

        # Group by (symbol, timeframe, horizon).
        groups: dict[tuple[str, str, str], list[dict]] = {}
        for r in evaluated:
            key = (r["symbol"], r["timeframe"], r["horizon"])
            groups.setdefault(key, []).append(r)

        results = []
        for (sym, tf, h), recs in groups.items():
            total = len(recs)
            correct = sum(1 for r in recs if r["accurate"])
            last_eval = max(
                (r["evaluated_at"] for r in recs if r["evaluated_at"]),
                default=None,
            )
            results.append(
                KronosMetricsResponse(
                    symbol=sym,
                    timeframe=tf,
                    horizon=h,
                    total_predictions=total,
                    correct_predictions=correct,
                    accuracy=Decimal(str(round(correct / total, 4))) if total else Decimal("0"),
                    last_evaluated_at=last_eval,
                )
            )
        return results

    # -- DB helpers -----------------------------------------------------------

    async def _persist_record(self, record: dict[str, Any]) -> None:
        from uuid import UUID

        from app.persistence.models.kronos_prediction import KronosPredictionRecord

        async with self._session_factory() as session:
            row = KronosPredictionRecord(
                id=UUID(record["id"]),
                symbol=record["symbol"],
                timeframe=record["timeframe"],
                horizon=record["horizon"],
                predicted_direction=record["predicted_direction"],
                predicted_at=record["predicted_at"],
            )
            session.add(row)
            await session.commit()

    async def _evaluate_db(
        self, prediction_id: str, actual_direction: str
    ) -> bool | None:
        from uuid import UUID

        from sqlalchemy import select

        from app.persistence.models.kronos_prediction import KronosPredictionRecord

        async with self._session_factory() as session:
            result = await session.execute(
                select(KronosPredictionRecord).where(
                    KronosPredictionRecord.id == UUID(prediction_id)
                )
            )
            row = result.scalar_one_or_none()
            if row is None:
                return None
            accurate = row.predicted_direction == actual_direction
            row.actual_direction = actual_direction
            row.accurate = accurate
            row.evaluated_at = datetime.now(timezone.utc)
            await session.commit()
            return accurate

    async def _metrics_from_db(
        self,
        symbol: str | None,
        timeframe: str | None,
        horizon: str | None,
    ) -> list[KronosMetricsResponse]:
        from sqlalchemy import case, func, select

        from app.persistence.models.kronos_prediction import KronosPredictionRecord

        async with self._session_factory() as session:
            query = (
                select(
                    KronosPredictionRecord.symbol,
                    KronosPredictionRecord.timeframe,
                    KronosPredictionRecord.horizon,
                    func.count().label("total"),
                    func.sum(
                        case(
                            (KronosPredictionRecord.accurate == True, 1),  # noqa: E712
                            else_=0,
                        )
                    ).label("correct"),
                    func.max(KronosPredictionRecord.evaluated_at).label("last_eval"),
                )
                .where(KronosPredictionRecord.accurate.isnot(None))
                .group_by(
                    KronosPredictionRecord.symbol,
                    KronosPredictionRecord.timeframe,
                    KronosPredictionRecord.horizon,
                )
            )

            if symbol:
                query = query.where(KronosPredictionRecord.symbol == symbol)
            if timeframe:
                query = query.where(KronosPredictionRecord.timeframe == timeframe)
            if horizon:
                query = query.where(KronosPredictionRecord.horizon == horizon)

            result = await session.execute(query)
            rows = result.all()

            return [
                KronosMetricsResponse(
                    symbol=r.symbol,
                    timeframe=r.timeframe,
                    horizon=r.horizon,
                    total_predictions=r.total,
                    correct_predictions=r.correct or 0,
                    accuracy=(
                        Decimal(str(round(r.correct / r.total, 4)))
                        if r.total
                        else Decimal("0")
                    ),
                    last_evaluated_at=r.last_eval,
                )
                for r in rows
            ]
