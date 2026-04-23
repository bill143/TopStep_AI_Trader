"""KronosContextFormatter — renders predictions as LLM-readable context.

Used by the Market Analyst and Trader nodes to inject Kronos forecast data
into their LLM prompts. The output is a plain-text block that the LLM can
reason about without needing to parse JSON.
"""

from __future__ import annotations

from app.contracts.ml import KronosPrediction


class KronosContextFormatter:
    """Formats Kronos predictions for inclusion in agent prompts."""

    @staticmethod
    def render(predictions: list[KronosPrediction], symbol: str = "") -> str:
        """Render a list of predictions as a human-readable context block.

        Args:
            predictions: List of KronosPrediction objects (one per horizon).
            symbol: Optional symbol name for context.

        Returns:
            Multi-line text block suitable for LLM prompt injection.
        """
        if not predictions:
            return "Kronos forecast: (unavailable — no predictions generated)"

        lines: list[str] = []
        header = "Kronos K-Line Forecast"
        if symbol:
            header += f" — {symbol}"
        lines.append(header)
        lines.append("=" * len(header))

        for pred in predictions:
            direction_emoji = {
                "up": "BULLISH",
                "down": "BEARISH",
                "flat": "NEUTRAL",
            }.get(pred.direction, pred.direction.upper())

            lines.append(f"  Horizon {pred.horizon}:")
            lines.append(f"    Direction: {direction_emoji}")
            lines.append(f"    Probability up: {pred.probability_up}")
            lines.append(f"    Confidence: {pred.confidence}")
            lines.append(
                f"    Predicted range: {pred.predicted_range[0]} – {pred.predicted_range[1]}"
            )
            if pred.predicted_close is not None:
                lines.append(f"    Predicted close: {pred.predicted_close}")
            lines.append(f"    Model: {pred.model_version}")
            lines.append("")

        lines.append(
            "Note: Kronos forecasts are probabilistic. Low confidence or "
            "conflicting horizons should reduce position sizing."
        )

        return "\n".join(lines)

    @staticmethod
    def render_single(prediction: KronosPrediction) -> dict[str, str | float]:
        """Render a single prediction as a dict for GraphState.features injection.

        This matches the format already expected by the market_analyst prompt:
        ``{"direction": "up"|"down"|"flat", "confidence": 0..1, "horizon_bars": int}``
        """
        return {
            "direction": prediction.direction,
            "confidence": float(prediction.confidence),
            "horizon_bars": _horizon_label_to_bars(prediction.horizon),
            "probability_up": float(prediction.probability_up),
            "predicted_close": (
                float(prediction.predicted_close)
                if prediction.predicted_close is not None
                else None
            ),
        }


def _horizon_label_to_bars(horizon: str) -> int:
    """Best-effort conversion of a horizon label to bar count."""
    h = horizon.strip().lower()
    if h.endswith("h"):
        return int(h[:-1]) * 4  # assume 15m bars as default
    if h.endswith("d"):
        return int(h[:-1]) * 96
    return int(h.rstrip("m"))
