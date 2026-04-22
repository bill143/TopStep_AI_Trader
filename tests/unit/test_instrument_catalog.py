# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: TopStep instrument catalog + decimal tick math (feature #10)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Unit tests for instrument_catalog YAML loader and accessors."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from data.instruments.instrument_catalog import (
    Instrument,
    InstrumentCatalog,
    load_catalog_from_yaml,
)


@pytest.fixture
def valid_inst_data() -> dict:
    return {
        "symbol": "MES",
        "cme_symbol": "MES",
        "description": "Micro E-mini S&P 500",
        "asset_class": "equity_index",
        "tick_size": "0.25",
        "tick_value": "1.25",
        "contract_size": "5",
        "session_open": "17:00",
        "session_close": "16:00",
        "rth_open": "08:30",
        "rth_close": "15:00",
        "initial_margin": "1650",
        "day_margin": "50",
        "min_stop_ticks": "4",
    }


class TestInstrument:
    def test_valid_instrument(self, valid_inst_data):
        inst = Instrument.model_validate(valid_inst_data)
        assert inst.symbol == "MES"
        assert inst.tick_size == Decimal("0.25")
        assert inst.tick_value == Decimal("1.25")

    def test_asset_class_validated(self, valid_inst_data):
        valid_inst_data["asset_class"] = "crypto"
        with pytest.raises(ValidationError):
            Instrument.model_validate(valid_inst_data)

    def test_frozen_cannot_mutate(self, valid_inst_data):
        inst = Instrument.model_validate(valid_inst_data)
        with pytest.raises(ValidationError):
            inst.symbol = "CHANGED"  # type: ignore[misc]

    def test_extra_fields_rejected(self, valid_inst_data):
        valid_inst_data["foo"] = "bar"
        with pytest.raises(ValidationError):
            Instrument.model_validate(valid_inst_data)

    def test_tick_math_property(self, valid_inst_data):
        inst = Instrument.model_validate(valid_inst_data)
        tm = inst.tick_math
        assert tm.tick_size == Decimal("0.25")
        assert tm.tick_value == Decimal("1.25")


class TestCatalogLookup:
    def test_get_returns_instrument(self, valid_inst_data):
        inst = Instrument.model_validate(valid_inst_data)
        cat = InstrumentCatalog(instruments=(inst,))
        assert cat.get("MES") is inst

    def test_get_missing_raises_keyerror(self, valid_inst_data):
        inst = Instrument.model_validate(valid_inst_data)
        cat = InstrumentCatalog(instruments=(inst,))
        with pytest.raises(KeyError):
            cat.get("BTC")

    def test_contains(self, valid_inst_data):
        inst = Instrument.model_validate(valid_inst_data)
        cat = InstrumentCatalog(instruments=(inst,))
        assert "MES" in cat
        assert "BTC" not in cat

    def test_symbols_tuple(self, valid_inst_data):
        inst = Instrument.model_validate(valid_inst_data)
        cat = InstrumentCatalog(instruments=(inst,))
        assert cat.symbols == ("MES",)


class TestYamlLoader:
    def test_loads_real_topstep_yaml(self, project_root: Path):
        path = project_root / "config" / "symbols" / "topstep_instruments.yaml"
        cat = load_catalog_from_yaml(path)
        # 16 instruments specified in Phase 1 spec.
        assert len(cat.instruments) == 16
        for code in ("NQ", "MNQ", "ES", "MES", "RTY", "M2K", "YM", "MYM",
                     "CL", "MCL", "GC", "MGC", "SI", "SIL", "NG", "HG"):
            assert code in cat, f"Expected {code} in catalog"

    def test_missing_file_raises(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            load_catalog_from_yaml(tmp_path / "nope.yaml")

    def test_empty_yaml_gives_empty_catalog(self, tmp_path: Path):
        p = tmp_path / "empty.yaml"
        p.write_text("")
        cat = load_catalog_from_yaml(p)
        assert cat.instruments == ()

    def test_invalid_record_raises(self, tmp_path: Path, valid_inst_data: dict):
        # Break one field and ensure validation fires.
        valid_inst_data["tick_size"] = "not-a-decimal"
        p = tmp_path / "bad.yaml"
        import yaml as _yaml

        p.write_text(_yaml.safe_dump({"instruments": [valid_inst_data]}))
        with pytest.raises(ValidationError):
            load_catalog_from_yaml(p)

    def test_real_catalog_tick_math_integration(self, project_root: Path):
        cat = load_catalog_from_yaml(project_root / "config" / "symbols" / "topstep_instruments.yaml")
        mes = cat.get("MES")
        assert mes.tick_math.risk_to_ticks(Decimal("12.50")) == 10  # $12.50 / $1.25 per tick
