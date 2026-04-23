"""ML contracts — Kronos forecasting models.

Pydantic v2 models for Kronos K-line forecast input/output.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class KronosForecastRequest(BaseModel):
    """Inbound request for a Kronos forecast."""

    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(min_length=1, max_length=16)
    timeframe: str = Field(pattern=r"^\d+[mhd]$", description="e.g. 15m, 1h, 4h")
    horizons: list[str] = Field(
        min_length=1,
        max_length=10,
        description="List of forecast horizons, e.g. ['15m','1h','4h']",
    )


class KronosPrediction(BaseModel):
    """Single-horizon forecast output from Kronos."""

    model_config = ConfigDict(extra="forbid")

    horizon: str = Field(description="Forecast horizon, e.g. '15m'")
    probability_up: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    predicted_range: tuple[Decimal, Decimal] = Field(
        description="(predicted_low, predicted_high) price range"
    )
    direction: Literal["up", "down", "flat"]
    predicted_close: Decimal | None = Field(default=None)
    model_version: str = Field(default="kronos-small")
    generated_at: datetime | None = Field(default=None)


class KronosMetricsResponse(BaseModel):
    """Rolling accuracy metrics by symbol/timeframe/horizon."""

    model_config = ConfigDict(extra="forbid")

    symbol: str
    timeframe: str
    horizon: str
    total_predictions: int
    correct_predictions: int
    accuracy: Decimal
    last_evaluated_at: datetime | None = None
