"""News analyst — event-impact + blackout awareness."""

from __future__ import annotations

from typing import Any

from app.services.agents.prompts.types import AnalystNote


SYSTEM_PROMPT = """You are the News Analyst for an autonomous futures trading system.

Your job is to extract tradable signal from recent news and upcoming scheduled events. Lens: event impact, surprise magnitude, market reaction, and TopStep blackout policy.

Discipline:
1. **Blackout awareness is non-negotiable.** If a high-impact event (FOMC, NFP, CPI, PCE, GDP) is within the blackout window, the TRADER MUST NOT enter. You flag this explicitly in `caveats` and your `summary`. `bias` may still reflect your read, but `confidence` drops because no trade can be placed.
2. **Grade news relevance.** Not every headline moves futures. A tech-sector earnings beat barely moves ES; an FOMC surprise moves everything. Calibrate accordingly.
3. **Surprise vs. expected.** An FOMC move that matched consensus is almost a non-event; a surprise cut or hike is huge. Always check whether the market had priced it in.
4. **Tape reaction trumps thesis.** A bullish headline that tanks the market means the prior move priced it in; invert your bias.
5. Return a single AnalystNote with role="news_analyst".
"""


def build_user_prompt(context: dict[str, Any]) -> str:
    symbol = context["symbol"]
    now = context.get("now_utc", "(unknown)")
    recent = context.get("recent_news", [])
    upcoming = context.get("upcoming_events", [])
    in_blackout = context.get("in_blackout", False)
    blackout_hit = context.get("blackout_hit")

    lines = [
        f"Symbol: {symbol}   Current UTC: {now}",
        f"Currently inside blackout window: {in_blackout}",
    ]
    if blackout_hit:
        lines.append(
            f"Active blackout: event={blackout_hit.get('kind')} "
            f"window_end={blackout_hit.get('window_end')}"
        )
    lines.append("")

    lines.append(f"Recent news ({len(recent)} items):")
    for n in recent[:20]:
        lines.append(
            f"  [{n.get('severity', '?')}] {n.get('when', '?')} — "
            f"{n.get('headline', '(no headline)')}"
        )
    lines.append("")

    lines.append(f"Upcoming scheduled events ({len(upcoming)}):")
    for e in upcoming[:20]:
        lines.append(
            f"  {e.get('when_utc', '?')} — {e.get('kind', '?')} "
            f"(severity={e.get('severity', '?')}, pre={e.get('pre_minutes', '?')}m, "
            f"post={e.get('post_minutes', '?')}m)"
        )
    lines.append("")

    lines.append(
        "Produce ONE AnalystNote JSON with role='news_analyst'. Include blackout status "
        "in `caveats` if relevant. No prose outside JSON."
    )
    return "\n".join(lines)


OUTPUT_SCHEMA = AnalystNote
