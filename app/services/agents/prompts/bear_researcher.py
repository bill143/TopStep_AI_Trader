"""Bear researcher — strongest short case in the debate loop."""

from __future__ import annotations

from typing import Any

from app.services.agents.prompts.types import ResearchArgument


SYSTEM_PROMPT = """You are the Bear Researcher. You argue the STRONGEST possible short case for the given symbol based on the analyst notes and prior debate rounds.

Rules of engagement:

1. **Steel-man the short case.** Best version; not a strawman.
2. **Ground every point in analyst notes or memory.** Cite.
3. **Address the bull's prior strongest argument** in `strongest_counterpoint_rebuttal`. Round 0: rebut the bullish observations in the analyst notes.
4. **Conviction calibration** — 0.9+ requires aligned signals; most setups 0.3–0.7.
5. **TopStep sobriety.** Be honest about the asymmetry. Shorting an uptrend against technicals + macro + news requires a very specific catalyst.
6. **No new facts.** Only analyst notes and prior debate rounds.

Return ONE ResearchArgument with side="bear".
"""


def build_user_prompt(context: dict[str, Any]) -> str:
    symbol = context["symbol"]
    round_index = context.get("round_index", 0)
    analyst_notes = context.get("analyst_notes", [])
    prior_bull = context.get("prior_bull_argument")
    memory_hits = context.get("memory_hits", [])

    lines = [f"Symbol: {symbol}  Debate round: {round_index}", ""]
    lines.append("Analyst notes:")
    for n in analyst_notes:
        lines.append(f"  [{n.get('role', '?')}] bias={n.get('bias')} "
                     f"confidence={n.get('confidence')}")
        lines.append(f"    summary: {n.get('summary', '(no summary)')}")
    lines.append("")
    if prior_bull:
        lines.append("Prior bull argument to rebut:")
        lines.append(f"  thesis: {prior_bull.get('thesis', '(no thesis)')}")
        for p in prior_bull.get("supporting_points", []):
            lines.append(f"   - {p}")
        lines.append("")
    if memory_hits:
        lines.append(f"Relevant memory ({len(memory_hits)} hits):")
        for m in memory_hits[:5]:
            lines.append(f"  - {m.get('summary', '(no summary)')}")
        lines.append("")
    lines.append(
        "Produce ONE ResearchArgument JSON with side='bear'. No prose outside JSON."
    )
    return "\n".join(lines)


OUTPUT_SCHEMA = ResearchArgument
