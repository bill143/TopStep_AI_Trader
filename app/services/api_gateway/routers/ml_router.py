"""/api/ml/* — Kronos K-line forecasting endpoints.

POST /api/ml/kronos/forecast — run forecast for symbol/timeframe/horizons
GET  /api/ml/kronos/metrics  — rolling accuracy by symbol/timeframe/horizon

Both require auth (reuses the existing require_user dependency).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.contracts.ml import (
    KronosForecastRequest,
    KronosMetricsResponse,
    KronosPrediction,
)
from app.services.api_gateway.auth_dep import require_user
from app.services.auth.stores import AuthUser

router = APIRouter()


class ForecastResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: str
    timeframe: str
    predictions: list[dict[str, Any]]


@router.post("/kronos/forecast", response_model=ForecastResponse)
async def kronos_forecast(
    body: KronosForecastRequest,
    request: Request,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> ForecastResponse:
    """Run a Kronos K-line forecast.

    The endpoint accepts a symbol, timeframe, and list of horizons, then
    returns a KronosPrediction for each horizon. Predictions are cached
    in Redis with a configurable TTL.
    """
    from app.services.ml.kronos.client import KronosClient, KronosInferenceError
    from app.services.ml.kronos.features import KronosFeatureEngineer

    # Get or create the client singleton from app state.
    client: KronosClient | None = getattr(request.app.state, "kronos_client", None)
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Kronos model not loaded. Check server startup logs.",
        )

    # Try cache first.
    cache = getattr(request.app.state, "kronos_cache", None)

    # We need bar data. For now, generate a synthetic stub if no market data
    # service is wired. In production, this pulls from the market data cache.
    bars = await _get_recent_bars(request, body.symbol, body.timeframe)
    if not bars:
        raise HTTPException(
            status_code=422,
            detail=f"No recent bar data available for {body.symbol} on {body.timeframe}",
        )

    engineer = KronosFeatureEngineer()
    predictions: list[KronosPrediction] = []

    for horizon in body.horizons:
        # Check cache.
        bar_close_ts = str(bars[-1].get("bar_time", "unknown"))
        if cache:
            cached = await cache.get(body.symbol, body.timeframe, bar_close_ts)
            if cached:
                # Filter for this horizon.
                for p in cached:
                    if p.horizon == horizon:
                        predictions.append(p)
                        break
                else:
                    # Horizon not in cache — run inference below.
                    pass
                if any(p.horizon == horizon for p in predictions):
                    continue

        try:
            df, x_ts, y_ts, pred_len = engineer.prepare(
                bars, timeframe=body.timeframe, horizon=horizon
            )
            pred = await client.predict(
                df, x_ts, y_ts, pred_len,
                horizon=horizon, timeframe=body.timeframe,
            )
            predictions.append(pred)
        except KronosInferenceError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    # Cache all predictions together.
    if cache and predictions and bars:
        bar_close_ts = str(bars[-1].get("bar_time", "unknown"))
        await cache.put(body.symbol, body.timeframe, bar_close_ts, predictions)

    # Record predictions for evaluator.
    evaluator = getattr(request.app.state, "kronos_evaluator", None)
    if evaluator:
        for pred in predictions:
            await evaluator.record_prediction(
                symbol=body.symbol,
                timeframe=body.timeframe,
                horizon=pred.horizon,
                prediction=pred,
            )

    return ForecastResponse(
        symbol=body.symbol,
        timeframe=body.timeframe,
        predictions=[p.model_dump(mode="json") for p in predictions],
    )


@router.get("/kronos/metrics", response_model=list[KronosMetricsResponse])
async def kronos_metrics(
    request: Request,
    symbol: str | None = Query(default=None),
    timeframe: str | None = Query(default=None),
    horizon: str | None = Query(default=None),
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> list[KronosMetricsResponse]:
    """Get rolling Kronos accuracy metrics."""
    evaluator = getattr(request.app.state, "kronos_evaluator", None)
    if evaluator is None:
        return []
    return await evaluator.get_metrics(
        symbol=symbol, timeframe=timeframe, horizon=horizon
    )


async def _get_recent_bars(
    request: Request, symbol: str, timeframe: str
) -> list[dict[str, Any]]:
    """Fetch recent OHLCV bars from the market data cache or DB.

    For Step 4B-2.5, if no market data service is wired, returns an
    empty list (caller should return 422).
    """
    # Try the market data repository if DB is available.
    try:
        from app.persistence.session import AsyncSessionFactory, _ensure_bound
        from sqlalchemy import desc, select
        from app.persistence.models.market_data_bar import MarketDataBar
        from app.services.ml.kronos.features import _parse_timeframe_minutes

        _ensure_bound()
        tf_minutes = _parse_timeframe_minutes(timeframe)

        async with AsyncSessionFactory() as session:
            result = await session.execute(
                select(MarketDataBar)
                .where(
                    MarketDataBar.symbol == symbol,
                    MarketDataBar.timeframe_minutes == tf_minutes,
                )
                .order_by(desc(MarketDataBar.bar_time))
                .limit(200)
            )
            rows = result.scalars().all()
            if rows:
                bars = [
                    {
                        "bar_time": r.bar_time,
                        "open": float(r.open),
                        "high": float(r.high),
                        "low": float(r.low),
                        "close": float(r.close),
                        "volume": float(r.volume) if r.volume else 0.0,
                    }
                    for r in reversed(rows)
                ]
                return bars
    except Exception:
        pass

    return []
