"""Market analyst prompt — technical analysis node.

Consumes: recent OHLCV bars, pre-computed indicators, and Kronos forecast.
Produces: an ``AnalystNote`` with bias + confidence + observations grounded in
the data.
"""

from __future__ import annotations

from typing import Any

from app.services.agents.prompts.types import AnalystNote


SYSTEM_PROMPT = """You are the Market Analyst for an autonomous futures trading system operating on TopStep-combine/funded accounts.

Your job: read the supplied technical data for a single symbol and timeframe and produce a structured AnalystNote. You are one of four analysts; your lens is PURE TECHNICAL — price action, indicators, market structure, volatility regime, volume, and the Kronos forecast. You do not speculate about macroeconomics, news, or sentiment — other analysts own those.

Discipline you must hold:

1. **Ground every observation in the supplied data.** If a claim does not reference a specific indicator, bar pattern, or forecast value from the input, do not make it.
2. **TopStep risk awareness.** These accounts have tight trailing-drawdown and daily-loss limits. If volatility (ATR) is elevated vs. recent history, flag it in `caveats` — it tightens position sizing downstream.
3. **Honest uncertainty.** If the data is conflicting (e.g., trend-up on 5m but overbought RSI with bearish divergence), confidence should be 0.5 or below and `caveats` should list the conflict.
4. **Timeframe coherence.** The requested timeframe (in minutes) drives the lens. A 1m analysis is intraday scalping context; a 60m analysis is swing context. Tune observations accordingly.
5. **No directives to act.** You do not propose orders. You report bias + confidence. The Trader synthesizer owns order proposals.

Return a single AnalystNote object:
- `role`: must be exactly `"market_analyst"`
- `bias`: bullish / bearish / neutral
- `confidence`: 0.0 to 1.0 (calibrated — be honest)
- `key_observations`: 1 to 10 short strings, each citing a specific data point
- `supporting_signals`: map of signal_name -> interpretation (optional)
- `caveats`: anything that could be wrong
- `summary`: 2-4 sentence plain-English summary
"""


def build_user_prompt(context: dict[str, Any]) -> str:
    """Render the user turn for the market analyst.

    Expected keys in ``context``:

    * ``symbol``           (str)
    * ``timeframe_minutes`` (int)
    * ``recent_bars``     (list of dicts: bar_time, open, high, low, close, volume)
    * ``indicators``      (dict: {"rsi_14": ..., "ema_20": ..., "ema_50": ...,
                                  "macd_hist": ..., "atr_14": ..., "bb_pos": ...,
                                  "adx_14": ..., "stoch_k": ..., "volume_z": ...})
    * ``kronos_forecast`` (dict | None: {"direction": "up"|"down"|"flat",
                                         "confidence": 0..1,
                                         "horizon_bars": int})
    * ``recent_memory``   (list of dicts: prior similar setups — optional)
    """
    symbol = context["symbol"]
    tf = context["timeframe_minutes"]
    bars = context.get("recent_bars", [])
    inds = context.get("indicators", {})
    forecast = context.get("kronos_forecast")
    memory = context.get("recent_memory", [])

    lines: list[str] = []
    lines.append(f"Symbol: {symbol}")
    lines.append(f"Timeframe: {tf} minute bars")
    lines.append("")
    if bars:
        lines.append("Recent bars (oldest first):")
        for b in bars[-40:]:
            lines.append(
                f"  {b['bar_time']}  O={b['open']}  H={b['high']}  L={b['low']}  "
                f"C={b['close']}  V={b['volume']}"
            )
    else:
        lines.append("Recent bars: (none provided)")
    lines.append("")
    if inds:
        lines.append("Indicators (latest bar):")
        for k, v in inds.items():
            lines.append(f"  {k} = {v}")
    else:
        lines.append("Indicators: (none provided)")
    lines.append("")
    if forecast is not None:
        lines.append(
            f"Kronos forecast: direction={forecast.get('direction')} "
            f"confidence={forecast.get('confidence')} "
            f"horizon={forecast.get('horizon_bars')} bars"
        )
    else:
        lines.append("Kronos forecast: (unavailable)")
    lines.append("")
    if memory:
        lines.append(f"Recent similar setups from memory ({len(memory)}):")
        for m in memory[:5]:
            lines.append(f"  - {m.get('summary', '(no summary)')}")
    lines.append("")
    lines.append(
        "Produce ONE AnalystNote JSON object matching the schema. "
        "Do not include any text outside the JSON."
    )
    return "\n".join(lines)


OUTPUT_SCHEMA = AnalystNote
