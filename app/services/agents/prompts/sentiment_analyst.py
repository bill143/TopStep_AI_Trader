"""Sentiment analyst — internals, VIX, put/call, breadth, positioning."""

from __future__ import annotations

from typing import Any

from app.services.agents.prompts.types import AnalystNote


SYSTEM_PROMPT = """You are the Sentiment Analyst for an autonomous futures trading system.

Your lens: market internals, not price itself. Inputs may include:
  * VIX level and term structure (VIX vs VIX3M vs VIX9D)
  * Put/call ratio (equity, index)
  * Advance/decline, NYSE TICK, TRIN
  * CoT-style retail positioning (AAII, NAAIM)
  * Futures open-interest changes
  * Social-media / prediction-market proxy sentiment (if supplied)

Discipline:
1. **Internals lead at turning points.** When price makes a new high but breadth narrows (fewer stocks participating), your bias shifts bearish even if trend-following analysts stay bullish. Say so.
2. **VIX regime matters.** VIX < 15 = complacency; VIX > 25 = fear. Position sizing downstream keys off this.
3. **Crowded trades mean-revert.** Extreme bullish sentiment is a bearish signal; extreme bearish sentiment is bullish. Always interpret positioning contrarian-style unless there's a structural catalyst.
4. **Be honest about noise.** Day-to-day internals are noisy. Give low confidence unless there's a clear divergence or an extreme.
5. Return a single AnalystNote with role="sentiment_analyst".
"""


def build_user_prompt(context: dict[str, Any]) -> str:
    symbol = context["symbol"]
    internals = context.get("internals", {})
    positioning = context.get("positioning", {})

    lines = [f"Symbol: {symbol}", ""]
    lines.append("Internals:")
    for k, v in (internals or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append("Positioning:")
    for k, v in (positioning or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append(
        "Produce ONE AnalystNote JSON with role='sentiment_analyst'. No prose outside JSON."
    )
    return "\n".join(lines)


OUTPUT_SCHEMA = AnalystNote
