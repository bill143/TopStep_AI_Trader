# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - RBAC tests
# Author: TopStep AI Trader project - Date: 2026-04-21

"""RBAC tests."""

from __future__ import annotations

import pytest

from app.services.auth import rbac


class TestAllows:
    def test_viewer_read_only(self):
        assert rbac.allows("viewer", "user.read")
        assert not rbac.allows("viewer", "user.write")
        assert not rbac.allows("viewer", "order.write")

    def test_trader_cannot_admin(self):
        assert rbac.allows("trader", "order.write")
        assert rbac.allows("trader", "broker_key.write")
        assert not rbac.allows("trader", "user.admin")
        assert not rbac.allows("trader", "risk.reset_kill_switch")
        assert not rbac.allows("trader", "audit.read")

    def test_admin_all_actions(self):
        for action in ("user.admin", "risk.reset_kill_switch", "audit.read", "order.manual_override"):
            assert rbac.allows("admin", action)


class TestRequire:
    def test_require_happy(self):
        rbac.require("admin", "user.admin")  # no raise

    def test_require_denied(self):
        with pytest.raises(PermissionError):
            rbac.require("viewer", "order.write")
