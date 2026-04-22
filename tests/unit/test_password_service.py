# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - password service tests
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Password service unit tests."""

from __future__ import annotations

import pytest

from app.services.auth.password import PasswordService


class TestPasswordService:
    def test_hash_and_verify(self):
        svc = PasswordService(cost=10)
        hashed = svc.hash("correct horse battery staple")
        assert hashed.startswith("$2")  # bcrypt prefix
        assert svc.verify("correct horse battery staple", hashed)

    def test_wrong_password_rejected(self):
        svc = PasswordService(cost=10)
        hashed = svc.hash("alpha")
        assert not svc.verify("beta", hashed)

    def test_empty_password_rejected_on_hash(self):
        svc = PasswordService(cost=10)
        with pytest.raises(ValueError):
            svc.hash("")

    def test_over_72_bytes_rejected_on_hash(self):
        svc = PasswordService(cost=10)
        with pytest.raises(ValueError):
            svc.hash("x" * 80)

    def test_verify_with_empty_hash(self):
        svc = PasswordService(cost=10)
        assert not svc.verify("anything", "")

    def test_verify_with_garbage_hash(self):
        svc = PasswordService(cost=10)
        assert not svc.verify("anything", "not-a-real-hash")

    def test_cost_bounds(self):
        with pytest.raises(ValueError):
            PasswordService(cost=9)
        with pytest.raises(ValueError):
            PasswordService(cost=16)

    def test_cost_exposed(self):
        assert PasswordService(cost=12).cost == 12

    def test_hashes_differ_per_call(self):
        svc = PasswordService(cost=10)
        a = svc.hash("same-password")
        b = svc.hash("same-password")
        assert a != b  # random salt
        assert svc.verify("same-password", a)
        assert svc.verify("same-password", b)
