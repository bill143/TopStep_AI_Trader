# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: test infrastructure (shared fixtures)
# Source repo NOT copied. Specification-based reimplementation only.
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Shared pytest fixtures for the TopStep AI Trader test suite.

All tests use Decimal for price math and never make network calls.
External dependencies (brokers, LLMs, market data) are stubbed via Protocols
so unit tests are hermetic.
"""

from __future__ import annotations

import sys
from decimal import Decimal, getcontext
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 28 is Python's Decimal default; make it explicit so all tests see the same precision.
getcontext().prec = 28


@pytest.fixture
def d():
    """Shortcut: convert a string/int/float to Decimal for clean test assertions."""
    return Decimal


@pytest.fixture
def project_root() -> Path:
    return ROOT
