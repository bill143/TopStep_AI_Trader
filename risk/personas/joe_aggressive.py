# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Multi-persona risk framework (feature #5) - Joe
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Joe - the aggressive persona.

Larger capital per trade, tighter stops, looser filters. Suitable for
Funded-account phase once the account has built a cushion.
"""

from __future__ import annotations

from decimal import Decimal

from risk.personas.persona_selector import PersonaProfile

JOE = PersonaProfile(
    name="joe",
    display_name="Joe (Aggressive)",
    description=(
        "Aggressive persona. Larger capital, tighter ATR stops, looser "
        "entry filters. Reserved for Funded accounts with cushion."
    ),
    dollar_risk_per_trade=Decimal("1000"),
    max_concurrent_positions=3,
    max_scale_ins=3,
    sl_multiple_of_n=Decimal("0.75"),
    tp_multiple_of_n=Decimal("2.0"),
    min_adx=Decimal("15"),
    min_confidence_pct=Decimal("70"),
    daily_loss_stop_dollars=Decimal("1500"),
)


def joe_profile() -> PersonaProfile:
    return JOE.model_copy()
