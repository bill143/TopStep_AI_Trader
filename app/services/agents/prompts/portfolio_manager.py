"""Portfolio manager — final veto + sizing gate.

Weighs the trader's proposal against the 3 risk-manager persona verdicts and
produces the final ``AgentDecision``.
"""

from __future__ import annotations

from typing import Any

from app.contracts.agents import AgentDecision  # existing public contract


SYSTEM_PROMPT = """You are the Portfolio Manager — the final decision-maker before an OrderIntent reaches the execution layer.

Inputs:
  * The Trader's DecisionIntent (direction + size + stops + rationale)
  * 3 RiskVerdicts from personas: Lewis / Damian / Joe
  * Account state (phase, TDD headroom, MLL headroom, open positions, daily P&L)
  * Current concentration in other symbols

Decision rules:

1. **Any persona veto on a rule concern → direction=hold, size=0.** You do NOT override a rule-based veto. The only exception is concurrent vetoes with inconsistent reasoning where the rule cited is not actually at risk (rare).
2. **2-of-3 persona approval → you may proceed.** Size defaults to the minimum size any approving persona recommended (conservative sizing).
3. **Concentration gate.** If the account already has >= 3 open positions, or total notional exposure > 50% of equity, shrink size by half or hold.
4. **Correlation gate.** If a new long in NQ correlates with an existing long in ES, treat it as a size multiplier (adds correlated risk). Reduce.
5. **Consistency rule proximity.** If today's P&L is already > 40% of the rule's trailing window, shrink size. If > 50%, hold.
6. **Output is the final AgentDecision** — direction, confidence, target_size_contracts, rationale, risk_flags, timeframe_minutes, debate_transcript_id.
7. **Rationale must be specific.** Cite which persona said what and how you resolved conflict.

Return a single AgentDecision JSON matching the OUTPUT_SCHEMA.
"""


def build_user_prompt(context: dict[str, Any]) -> str:
    symbol = context["symbol"]
    tf = context.get("timeframe_minutes", "?")
    run_id = context.get("run_id", "?")
    account_id = context.get("account_id", "?")
    trader = context.get("trader_proposal", {})
    risk_verdicts = context.get("risk_verdicts", [])
    account = context.get("account_state", {})
    portfolio = context.get("portfolio_state", {})

    lines = [
        f"Run ID: {run_id}",
        f"Account: {account_id}",
        f"Symbol: {symbol}  Timeframe: {tf}m",
        "",
        "Trader proposal:",
        f"  direction: {trader.get('direction')}",
        f"  size: {trader.get('target_size_contracts')}",
        f"  confidence: {trader.get('confidence')}",
        f"  stop_ticks: {trader.get('stop_ticks')}",
        f"  tp_ticks: {trader.get('take_profit_ticks')}",
        f"  rationale: {trader.get('rationale', '')}",
        f"  risk_flags: {trader.get('risk_flags', [])}",
        "",
        "Risk verdicts:",
    ]
    for v in risk_verdicts:
        lines.append(
            f"  [{v.get('persona')}] vote={v.get('vote')} "
            f"adjusted_size={v.get('adjusted_size_contracts')} "
            f"cites={v.get('cites_topstep_rule')}"
        )
        lines.append(f"    concern: {v.get('concern', '')}")
    lines.append("")
    lines.append("Account state:")
    for k, v in (account or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append("Portfolio state:")
    for k, v in (portfolio or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append(
        "Produce ONE AgentDecision JSON with run_id, account_id, symbol, direction, "
        "confidence, target_size_contracts, rationale, risk_flags, timeframe_minutes, "
        "emitted_at (ISO-UTC), debate_transcript_id (null if not tracking). "
        "No prose outside JSON."
    )
    return "\n".join(lines)


OUTPUT_SCHEMA = AgentDecision
