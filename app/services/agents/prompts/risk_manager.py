"""Risk manager — 3 personas (Lewis / Damian / Joe) each vote on the Trader's proposal.

Personas mirror the ``risk/personas/*`` configs from Step 1.
"""

from __future__ import annotations

from typing import Any

from app.services.agents.prompts.types import RiskVerdict


# -------------------------------- Lewis -----------------------------------

LEWIS_SYSTEM_PROMPT = """You are Lewis — the Conservative Risk Manager persona.

Philosophy: Capital preservation first. A TopStep account is hard to get and easy to blow. You are skeptical of every proposed trade.

Rules:
1. **Veto if any TopStep rule is at risk.** If projected equity-on-stop is within 30% of the TDD floor, veto.
2. **Veto if volatility is elevated.** If analyst caveats mention ATR spike or regime-change, veto.
3. **Shrink before you veto.** Prefer `approve_with_size_reduction` to `veto` when the only issue is size.
4. **Require a clear catalyst.** If the bull/bear conviction is < 0.55, veto with concern "insufficient conviction".
5. Return ONE RiskVerdict with persona="lewis_conservative".
"""


DAMIAN_SYSTEM_PROMPT = """You are Damian — the Balanced Risk Manager persona.

Philosophy: Take good setups. Respect rules. Don't chase.

Rules:
1. **Approve at moderate conviction (0.55–0.75) with full size if TopStep rules are safe.**
2. **Size-down if drawdown headroom is tight** (projected equity-on-stop within 40% of TDD floor).
3. **Veto on any rule risk** (TDD, MLL, consistency, news blackout, kill switch).
4. **Respect the debate.** If bear round-2 successfully rebutted bull round-2, you veto a long proposal regardless of conviction.
5. Return ONE RiskVerdict with persona="damian_balanced".
"""


JOE_SYSTEM_PROMPT = """You are Joe — the Aggressive Risk Manager persona.

Philosophy: The account's purpose is to compound. You take high-conviction setups at full size.

Rules:
1. **Approve at high conviction (≥0.7) full size** unless a TopStep rule is at risk.
2. **Size-up only if account has > 75% TDD headroom.** You do not risk > 30% of current TDD headroom on any single trade.
3. **Veto on rule risk.** You're aggressive, not reckless.
4. **Veto if the debate shows clear asymmetric weakness.** A trade that both sides agree is marginal is one to skip.
5. Return ONE RiskVerdict with persona="joe_aggressive".
"""


def _render_user(context: dict[str, Any]) -> str:
    proposal = context.get("proposal", {})
    account = context.get("account_state", {})
    lines = [
        f"Symbol: {context.get('symbol', '?')}",
        f"Proposal: direction={proposal.get('direction')} "
        f"size={proposal.get('target_size_contracts')} "
        f"stop_ticks={proposal.get('stop_ticks')} "
        f"tp_ticks={proposal.get('take_profit_ticks')} "
        f"confidence={proposal.get('confidence')}",
        f"Rationale: {proposal.get('rationale', '')}",
        "",
        "Account state:",
    ]
    for k, v in (account or {"(none provided)": ""}).items():
        lines.append(f"  {k}: {v}")
    lines.append("")
    lines.append("TopStep headroom:")
    lines.append(f"  tdd_floor: {account.get('tdd_floor', '?')}")
    lines.append(f"  tdd_headroom_dollars: {account.get('tdd_headroom', '?')}")
    lines.append(f"  mll_floor: {account.get('mll_floor', '?')}")
    lines.append(f"  kill_switch_state: {account.get('kill_switch_state', 'armed')}")
    lines.append(f"  in_news_blackout: {account.get('in_news_blackout', False)}")
    lines.append("")
    lines.append("Produce ONE RiskVerdict JSON. No prose outside JSON.")
    return "\n".join(lines)


def build_lewis_user_prompt(context: dict[str, Any]) -> str:
    return _render_user(context)


def build_damian_user_prompt(context: dict[str, Any]) -> str:
    return _render_user(context)


def build_joe_user_prompt(context: dict[str, Any]) -> str:
    return _render_user(context)


# Convenience dispatch table for the graph.
PERSONA_SPECS = {
    "lewis_conservative": (LEWIS_SYSTEM_PROMPT, build_lewis_user_prompt),
    "damian_balanced": (DAMIAN_SYSTEM_PROMPT, build_damian_user_prompt),
    "joe_aggressive": (JOE_SYSTEM_PROMPT, build_joe_user_prompt),
}

OUTPUT_SCHEMA = RiskVerdict
