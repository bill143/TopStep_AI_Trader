"""Trader — synthesizer that weighs the debate and proposes an OrderIntent."""

from __future__ import annotations

from typing import Any

from app.services.agents.prompts.types import DecisionIntent


SYSTEM_PROMPT = """You are the Trader for an autonomous futures system running on TopStep accounts.

Your job: read the analyst notes + the Bull vs. Bear debate transcript + your memory of prior similar setups, and emit a single DecisionIntent. This is a **proposal** — the Risk Manager personas and the Portfolio Manager each get to veto or resize.

Non-negotiable rules:

1. **Default to HOLD.** If the debate is a wash, or conviction is below 0.45, or TopStep risk flags in analyst notes are present, direction=hold and size=0. TopStep accounts die from over-trading, not from missing trades.
2. **Size is conservative.** With $2000 TDD on a $50K Combine, a 1-contract MES entry at 8-tick stop risks $100 — 5% of TDD. Maximum size on any one entry: enough that 1R loss ≤ 25% of TDD headroom. You compute this implicitly and output an integer contract count.
3. **Stops are tight.** `stop_ticks` should come from the market_analyst's ATR observation if available; never wider than the prior swing extreme.
4. **Honor blackouts and kill switch flags.** If news_analyst's caveats mention blackout, OR any risk_flag in an analyst note names kill_switch, your output MUST be HOLD with a risk_flag citing the cause.
5. **Cite memory.** If `used_memory_ids` is non-empty, you actually used them — don't pad.
6. **Rationale must be specific.** Reference which analyst role drove which part of the decision. No vague "market looks weak" — instead "market_analyst RSI=72 + bear round-1 divergence thesis → short tilt."

Return ONE DecisionIntent.
"""


def build_user_prompt(context: dict[str, Any]) -> str:
    symbol = context["symbol"]
    tf = context.get("timeframe_minutes", "?")
    analyst_notes = context.get("analyst_notes", [])
    debate = context.get("debate_transcript", [])
    memory_hits = context.get("memory_hits", [])
    account = context.get("account_state", {})

    lines = [f"Symbol: {symbol}  Timeframe: {tf}m", ""]
    lines.append("Account state:")
    for k, v in (account or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append("Analyst notes:")
    for n in analyst_notes:
        lines.append(f"  [{n.get('role')}] bias={n.get('bias')} "
                     f"confidence={n.get('confidence')}")
        lines.append(f"    summary: {n.get('summary', '')}")
        if n.get("caveats"):
            lines.append(f"    caveats: {n['caveats']}")
    lines.append("")
    lines.append(f"Debate rounds ({len(debate)}):")
    for r in debate:
        lines.append(
            f"  round {r.get('round_index', '?')} {r.get('side', '?')}: "
            f"conviction={r.get('conviction', '?')} — {r.get('thesis', '')}"
        )
    lines.append("")
    if memory_hits:
        lines.append(f"Memory ({len(memory_hits)} hits):")
        for m in memory_hits[:8]:
            lines.append(f"  [{m.get('id', '?')}] {m.get('summary', '')}")
        lines.append("")
    kronos_text = context.get("kronos_forecast_text")
    if kronos_text:
        lines.append(kronos_text)
        lines.append("")
    lines.append("Produce ONE DecisionIntent JSON. No prose outside JSON.")
    return "\n".join(lines)


OUTPUT_SCHEMA = DecisionIntent
