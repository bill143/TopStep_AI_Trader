# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - MFA (TOTP) tests
# Author: TopStep AI Trader project - Date: 2026-04-21

"""TOTP / MFA service unit tests."""

from __future__ import annotations

import pyotp
import pytest

from app.services.auth.mfa import MfaService, MfaVerificationError


class TestMfaService:
    def test_new_secret_is_base32(self):
        svc = MfaService()
        secret = svc.new_secret()
        assert len(secret) >= 16
        # Should round-trip through pyotp TOTP
        pyotp.TOTP(secret).now()

    def test_enrollment_embeds_issuer(self):
        svc = MfaService(issuer="Acme")
        enrollment = svc.enrollment("user@example.com")
        assert "Acme" in enrollment.otpauth_uri
        assert enrollment.otpauth_uri.startswith("otpauth://totp/")

    def test_enrollment_requires_email(self):
        with pytest.raises(ValueError):
            MfaService().enrollment("")

    def test_constructor_requires_issuer(self):
        with pytest.raises(ValueError):
            MfaService(issuer="")

    def test_verify_current_code(self):
        svc = MfaService()
        secret = svc.new_secret()
        code = pyotp.TOTP(secret).now()
        assert svc.verify(secret, code)

    def test_verify_bad_code_rejected(self):
        svc = MfaService()
        secret = svc.new_secret()
        assert not svc.verify(secret, "000000")

    def test_verify_non_numeric_rejected(self):
        svc = MfaService()
        secret = svc.new_secret()
        assert not svc.verify(secret, "abcdef")

    def test_verify_wrong_length_rejected(self):
        svc = MfaService()
        secret = svc.new_secret()
        assert not svc.verify(secret, "12345")
        assert not svc.verify(secret, "1234567")

    def test_verify_empty_inputs(self):
        svc = MfaService()
        assert not svc.verify("", "123456")
        assert not svc.verify("JBSWY3DPEHPK3PXP", "")

    def test_verify_or_raise_happy(self):
        svc = MfaService()
        secret = svc.new_secret()
        svc.verify_or_raise(secret, pyotp.TOTP(secret).now())

    def test_verify_or_raise_fails(self):
        svc = MfaService()
        with pytest.raises(MfaVerificationError):
            svc.verify_or_raise(svc.new_secret(), "000000")
