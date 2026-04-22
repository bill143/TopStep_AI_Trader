# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Multi-persona risk framework (feature #5) - Lewis
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Lewis - the risk-averse persona.

Small stake per trade, wide stops, high entry threshold. Designed for
TopStep Combines where a single TDD breach ends the evaluation.
"""

from __future__ import annotations

from decimal import Decimal

from risk.personas.persona_selector import PersonaProfile

LEWIS = PersonaProfile(
    name="lewis",
    display_name="Lewis (Conservative)",
    description=(
        "Risk-averse persona. Small capital commitment, wide ATR-based stops, "
        "high ADX + confidence thresholds. Best fit for TopStep Combine phase."
    ),
    dollar_risk_per_trade=Decimal("200"),
    max_concurrent_positions=1,
    max_scale_ins=1,
    sl_multiple_of_n=Decimal("1.5"),
    tp_multiple_of_n=Decimal("3.0"),
    min_adx=Decimal("25"),
    min_confidence_pct=Decimal("90"),
    daily_loss_stop_dollars=Decimal("300"),
)


def lewis_profile() -> PersonaProfile:
    """Return a fresh copy of the Lewis profile."""
    return LEWIS.model_copy()
