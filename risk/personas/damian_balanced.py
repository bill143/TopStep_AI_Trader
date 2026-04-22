# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Multi-persona risk framework (feature #5) - Damian
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Damian - the balanced persona (application default)."""

from __future__ import annotations

from decimal import Decimal

from risk.personas.persona_selector import PersonaProfile

DAMIAN = PersonaProfile(
    name="damian",
    display_name="Damian (Balanced)",
    description=(
        "Balanced persona between conservative and aggressive. Moderate capital, "
        "standard ATR brackets, middling entry filters. Application default."
    ),
    dollar_risk_per_trade=Decimal("500"),
    max_concurrent_positions=2,
    max_scale_ins=2,
    sl_multiple_of_n=Decimal("1.0"),
    tp_multiple_of_n=Decimal("2.5"),
    min_adx=Decimal("20"),
    min_confidence_pct=Decimal("80"),
    daily_loss_stop_dollars=Decimal("600"),
)


def damian_profile() -> PersonaProfile:
    return DAMIAN.model_copy()
