# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Fusion §D - Kelly sizer (classical)
# Source repos NOT copied. Kelly formula is public math; no code reuse.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Kelly fraction position sizing - fractional Kelly for real-world use.

Classical Kelly for asymmetric bets with edge p (win prob) and payoff ratio b:
    f* = (b*p - (1-p)) / b

Full Kelly is notoriously volatile; we default to ``fractional_multiplier=0.25``
(quarter-Kelly) to tame variance. The sizer returns a **fraction** of equity to
risk; downstream the fraction is capped by ``PhaseAwareSizer`` caps.

Inputs
------
* win_rate: 0 < p < 1
* avg_win_dollars, avg_loss_dollars: both > 0 (avg_loss magnitude, not signed)

Output
------
* fraction of equity to risk in (0, 1); 0 when Kelly says "don't bet".
"""

from __future__ import annotations

from decimal import Decimal


def kelly_fraction(
    win_rate: Decimal,
    avg_win_dollars: Decimal,
    avg_loss_dollars: Decimal,
    fractional_multiplier: Decimal = Decimal("0.25"),
    cap: Decimal = Decimal("0.05"),
) -> Decimal:
    """Compute the fraction of equity to risk on the next trade.

    ``fractional_multiplier`` scales full-Kelly (0.25 = quarter-Kelly).
    ``cap`` caps the returned fraction to protect against garbage-in inputs.
    Returns ``Decimal("0")`` when there is no edge.
    """
    if not (Decimal("0") < win_rate < Decimal("1")):
        raise ValueError(f"win_rate must be in (0, 1), got {win_rate}")
    if avg_win_dollars <= Decimal("0"):
        raise ValueError(f"avg_win_dollars must be > 0, got {avg_win_dollars}")
    if avg_loss_dollars <= Decimal("0"):
        raise ValueError(f"avg_loss_dollars must be > 0, got {avg_loss_dollars}")
    if fractional_multiplier <= Decimal("0") or fractional_multiplier > Decimal("1"):
        raise ValueError(
            f"fractional_multiplier must be in (0, 1], got {fractional_multiplier}"
        )
    if cap <= Decimal("0") or cap >= Decimal("1"):
        raise ValueError(f"cap must be in (0, 1), got {cap}")

    b = avg_win_dollars / avg_loss_dollars
    p = win_rate
    full_kelly = (b * p - (Decimal("1") - p)) / b
    if full_kelly <= Decimal("0"):
        return Decimal("0")
    fractional = full_kelly * fractional_multiplier
    return min(fractional, cap)


def kelly_contracts(
    equity_dollars: Decimal,
    win_rate: Decimal,
    avg_win_dollars: Decimal,
    avg_loss_dollars: Decimal,
    per_contract_risk_dollars: Decimal,
    fractional_multiplier: Decimal = Decimal("0.25"),
    cap: Decimal = Decimal("0.05"),
) -> int:
    """Convert a Kelly fraction to an integer contract count.

    Returns ``0`` when Kelly says not to bet or when the fraction doesn't
    cover a single contract's risk.
    """
    if per_contract_risk_dollars <= Decimal("0"):
        raise ValueError("per_contract_risk_dollars must be > 0")
    if equity_dollars <= Decimal("0"):
        return 0
    f = kelly_fraction(
        win_rate, avg_win_dollars, avg_loss_dollars, fractional_multiplier, cap
    )
    risk_budget = f * equity_dollars
    if risk_budget < per_contract_risk_dollars:
        return 0
    return int(risk_budget // per_contract_risk_dollars)
