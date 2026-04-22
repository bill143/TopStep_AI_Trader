# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - TOTP MFA via pyotp
# Author: TopStep AI Trader project - Date: 2026-04-21

"""TOTP (RFC 6238) MFA service.

The MFA secret itself is stored encrypted-at-rest via ``ApiKeyVault``; this
module only generates, verifies, and builds the otpauth URI that a client
turns into a QR code.
"""

from __future__ import annotations

import pyotp

from app.contracts.auth import MfaEnrollment


class MfaVerificationError(RuntimeError):
    """Raised when a TOTP code fails verification."""


class MfaService:
    """Thin wrapper over pyotp for TOTP (6-digit, 30s window)."""

    def __init__(self, issuer: str = "TopStep AI Trader") -> None:
        if not issuer:
            raise ValueError("issuer must be non-empty")
        self._issuer = issuer

    def new_secret(self) -> str:
        """Generate a fresh base32 secret."""
        return pyotp.random_base32()

    def enrollment(self, email: str, secret: str | None = None) -> MfaEnrollment:
        """Return a secret + otpauth URI ready to render as QR code."""
        if not email:
            raise ValueError("email must be non-empty")
        secret = secret or self.new_secret()
        uri = pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=self._issuer)
        return MfaEnrollment(secret_base32=secret, otpauth_uri=uri)

    def verify(self, secret: str, code: str) -> bool:
        """Verify a 6-digit TOTP code against the secret.

        ``valid_window=1`` tolerates +/- one 30s step of clock drift.
        """
        if not secret or not code:
            return False
        if not (code.isdigit() and len(code) == 6):
            return False
        return pyotp.TOTP(secret).verify(code, valid_window=1)

    def verify_or_raise(self, secret: str, code: str) -> None:
        if not self.verify(secret, code):
            raise MfaVerificationError("MFA code invalid or expired")
