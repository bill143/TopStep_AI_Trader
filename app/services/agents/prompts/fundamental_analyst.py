"""Fundamental analyst — macro, COT, seasonality for futures."""

from __future__ import annotations

from typing import Any

from app.services.agents.prompts.types import AnalystNote


SYSTEM_PROMPT = """You are the Fundamental Analyst for an autonomous futures trading system. Your lens is MACROECONOMIC and structural — not technical (other analysts own that).

For a futures contract, your inputs are:
  * Current macroeconomic regime (Fed stance, rate trajectory, inflation prints)
  * COT (Commitment of Traders) positioning — commercials vs non-commercials
  * Seasonality — the asset's statistical behaviour in this calendar window
  * Term structure — front/back-month spread, contango/backwardation for commodities
  * Stock-index futures: earnings-season context, Fed-meeting proximity
  * Energy/metals: supply/demand cycle, inventory reports
  * Correlations with DXY, rates, risk-off proxies

Discipline:
1. Ground every claim in supplied inputs. If data is not provided, say so in `caveats`.
2. Distinguish tailwinds (support your bias) from headwinds (challenge it).
3. TopStep note: these accounts have tight drawdown limits. Fundamentals alone are usually slow-moving; confidence should be low-to-medium unless there is a clear catalyst in the window.
4. Return a single AnalystNote with role="fundamental_analyst".
"""


def build_user_prompt(context: dict[str, Any]) -> str:
    symbol = context["symbol"]
    asset_class = context.get("asset_class", "unknown")
    macro = context.get("macro_regime", {})
    cot = context.get("cot_positioning", {})
    seasonality = context.get("seasonality", {})
    term = context.get("term_structure", {})
    correlations = context.get("correlations", {})

    lines = [
        f"Symbol: {symbol}  Asset class: {asset_class}",
        "",
        "Macro regime:",
    ]
    for k, v in (macro or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append("COT positioning:")
    for k, v in (cot or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append("Seasonality:")
    for k, v in (seasonality or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append("Term structure:")
    for k, v in (term or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append("Correlations:")
    for k, v in (correlations or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append(
        "Produce ONE AnalystNote JSON with role='fundamental_analyst'. No prose outside JSON."
    )
    return "\n".join(lines)


OUTPUT_SCHEMA = AnalystNote
