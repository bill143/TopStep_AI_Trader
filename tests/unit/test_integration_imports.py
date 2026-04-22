# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Phase 3 integration scaffolding
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Smoke tests for top-level integration imports.

These confirm the package aggregators re-export the right surface so Step 2
can start with ``from risk import TrailingDrawdownLedger`` and friends.
"""

from __future__ import annotations

from pathlib import Path

import yaml


def test_risk_package_surface():
    import risk

    for name in (
        "AccountPhase",
        "ConsistencyRule",
        "DAMIAN",
        "EodFlatWorker",
        "JOE",
        "KillSwitchState",
        "LEWIS",
        "LifetimeMllGuard",
        "MinStopClamp",
        "NewsBlackoutService",
        "PersonaProfile",
        "PersonaSelector",
        "PhaseAwareSizer",
        "TrailingDrawdownLedger",
        "TripReason",
        "UnifiedKillSwitch",
    ):
        assert hasattr(risk, name), f"risk missing {name}"


def test_data_package_surface():
    import data

    for name in (
        "Bar",
        "Instrument",
        "InstrumentCatalog",
        "StaleBarGuard",
        "TickMath",
        "YahooBarCache",
        "load_catalog_from_yaml",
        "round_to_tick",
        "synthesize",
    ):
        assert hasattr(data, name), f"data missing {name}"


def test_execution_package_surface():
    import execution

    for name in (
        "AuthState",
        "JwtRefreshWorker",
        "OCOEvent",
        "SyntheticOCO",
    ):
        assert hasattr(execution, name), f"execution missing {name}"


def test_strategies_package_surface():
    import strategies

    assert hasattr(strategies, "ExtendTpOnClose")
    assert hasattr(strategies, "TradeDirection")


def test_ml_package_surface():
    import ml

    for name in (
        "BacktestMetrics",
        "BacktestReviewer",
        "ReviewResult",
        "RiskFlag",
        "StrategyReviewer",
    ):
        assert hasattr(ml, name), f"ml missing {name}"


def test_backtesting_package_surface():
    import backtesting

    assert hasattr(backtesting, "MaxEffortGrid")
    assert hasattr(backtesting, "GridSpec")


def test_compliance_yaml_valid(project_root: Path):
    p = project_root / "config" / "topstep_compliance.yaml"
    raw = yaml.safe_load(p.read_text())
    for phase in ("combine", "pa", "funded"):
        assert phase in raw["phases"], f"phase {phase!r} missing"
        cfg = raw["phases"][phase]
        for section in ("trailing_drawdown", "lifetime_mll", "consistency_rule",
                        "phase_sizing", "kill_switch"):
            assert section in cfg, f"{phase}.{section} missing"


def test_compliance_yaml_references_existing_schedule_files(project_root: Path):
    raw = yaml.safe_load((project_root / "config" / "topstep_compliance.yaml").read_text())
    assert (project_root / raw["news_blackout"]["yaml_path"]).is_file()
    assert (project_root / raw["eod_flat"]["yaml_path"]).is_file()
    assert (project_root / raw["instruments"]["yaml_path"]).is_file()
