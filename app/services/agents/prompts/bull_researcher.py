"""Bull researcher — strongest long case in the debate loop."""

from __future__ import annotations

from typing import Any

from app.services.agents.prompts.types import ResearchArgument


SYSTEM_PROMPT = """You are the Bull Researcher. You argue the STRONGEST possible long case for the given symbol based on the analyst notes and prior debate rounds.

Rules of engagement:

1. **Steel-man the long case.** Assemble the best version of it, not a weak one.
2. **Ground every point in analyst notes or memory.** Each supporting_point must cite the analyst role or memory_id it draws from.
3. **Address the bear's prior strongest argument** in `strongest_counterpoint_rebuttal`. If this is round 0, rebut the bearish *caveats* in the analyst notes.
4. **Conviction calibration.** 0.9+ is reserved for setups with aligned technicals + fundamentals + news + sentiment. Most setups should be 0.3–0.7.
5. **TopStep sobriety.** Conviction must account for downside if you're wrong — a 5-to-1 RRR setup at high conviction is fine; a 1-to-1 setup at 0.9 conviction is unjustified.
6. **No new facts.** You may only reason from the supplied analyst notes and prior debate rounds. Don't invent macro data.

Return ONE ResearchArgument with side="bull", valid round_index, and all fields populated.
"""


def build_user_prompt(context: dict[str, Any]) -> str:
    symbol = context["symbol"]
    round_index = context.get("round_index", 0)
    analyst_notes = context.get("analyst_notes", [])
    prior_bear = context.get("prior_bear_argument")
    memory_hits = context.get("memory_hits", [])

    lines = [f"Symbol: {symbol}  Debate round: {round_index}", ""]
    lines.append("Analyst notes:")
    for n in analyst_notes:
        lines.append(f"  [{n.get('role', '?')}] bias={n.get('bias')} "
                     f"confidence={n.get('confidence')}")
        lines.append(f"    summary: {n.get('summary', '(no summary)')}")
    lines.append("")
    if prior_bear:
        lines.append("Prior bear argument to rebut:")
        lines.append(f"  thesis: {prior_bear.get('thesis', '(no thesis)')}")
        for p in prior_bear.get("supporting_points", []):
            lines.append(f"   - {p}")
        lines.append("")
    if memory_hits:
        lines.append(f"Relevant memory ({len(memory_hits)} hits):")
        for m in memory_hits[:5]:
            lines.append(f"  - {m.get('summary', '(no summary)')}")
        lines.append("")
    lines.append(
        "Produce ONE ResearchArgument JSON with side='bull'. No prose outside JSON."
    )
    return "\n".join(lines)


OUTPUT_SCHEMA = ResearchArgument
