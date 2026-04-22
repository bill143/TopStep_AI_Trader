# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - JWT access + refresh (HS256)
# Author: TopStep AI Trader project - Date: 2026-04-21

"""JWT access + refresh token service.

Design notes
------------
* HS256 by default (operator can flip to HS384/HS512 via AuthSettings).
* Access tokens are short-lived (default 15 min).
* Refresh tokens are long-lived (default 7 days) and **rotate on every use**:
  each refresh call mints a *new* refresh token and invalidates the old one.
  Rotation tracking is the caller's responsibility (DB table) - this service
  provides the cryptographic primitives.
* Every token carries: ``sub`` (user id), ``role`` (RBAC), ``jti`` (token id for
  revocation), ``type`` (access|refresh), ``iat``, ``exp``, ``iss``.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from jose import JWTError, jwt

from app.contracts.auth import TokenPair, UserRole


class TokenValidationError(RuntimeError):
    """Raised when a token is malformed, expired, or has a bad signature."""


TokenKind = Literal["access", "refresh"]


@dataclass(frozen=True)
class TokenClaims:
    sub: str  # user id (UUID string)
    role: UserRole
    jti: str  # unique token id - write into a revocation table if needed
    type: TokenKind
    iat: datetime
    exp: datetime
    iss: str


class JwtService:
    """Mint and validate JWT tokens.

    Parameters
    ----------
    secret:
        HMAC secret. Must be at least 32 bytes of entropy for HS256.
    algorithm:
        HS256 / HS384 / HS512. Default HS256.
    access_ttl_seconds:
        Lifetime of access tokens.
    refresh_ttl_seconds:
        Lifetime of refresh tokens.
    issuer:
        ``iss`` claim - embedded in tokens and enforced on validation.
    """

    def __init__(
        self,
        secret: str,
        algorithm: str = "HS256",
        access_ttl_seconds: int = 900,
        refresh_ttl_seconds: int = 604800,
        issuer: str = "topstep-ai-trader",
    ) -> None:
        if not secret or len(secret) < 32:
            raise ValueError("JWT secret must be at least 32 characters / bytes")
        if algorithm not in ("HS256", "HS384", "HS512"):
            raise ValueError(f"Unsupported JWT algorithm {algorithm!r}")
        if access_ttl_seconds <= 0 or refresh_ttl_seconds <= 0:
            raise ValueError("TTLs must be > 0")
        if refresh_ttl_seconds < access_ttl_seconds:
            raise ValueError("refresh TTL should be >= access TTL")
        self._secret = secret
        self._algorithm = algorithm
        self._access_ttl = int(access_ttl_seconds)
        self._refresh_ttl = int(refresh_ttl_seconds)
        self._issuer = issuer

    # --- mint ------------------------------------------------------------
    def _mint(self, *, user_id: UUID, role: UserRole, kind: TokenKind) -> tuple[str, str, datetime, datetime]:
        ttl = self._access_ttl if kind == "access" else self._refresh_ttl
        now = datetime.now(timezone.utc)
        exp = datetime.fromtimestamp(int(now.timestamp()) + ttl, tz=timezone.utc)
        jti = secrets.token_hex(16)
        payload = {
            "sub": str(user_id),
            "role": role,
            "jti": jti,
            "type": kind,
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
            "iss": self._issuer,
        }
        token = jwt.encode(payload, self._secret, algorithm=self._algorithm)
        return token, jti, now, exp

    def mint_pair(self, *, user_id: UUID, role: UserRole) -> TokenPair:
        access, _, _, _ = self._mint(user_id=user_id, role=role, kind="access")
        refresh, _, _, _ = self._mint(user_id=user_id, role=role, kind="refresh")
        return TokenPair(
            access_token=access,
            refresh_token=refresh,
            expires_in_seconds=self._access_ttl,
        )

    def mint_access(self, *, user_id: UUID, role: UserRole) -> str:
        tok, _, _, _ = self._mint(user_id=user_id, role=role, kind="access")
        return tok

    def mint_refresh(self, *, user_id: UUID, role: UserRole) -> tuple[str, str]:
        """Return (token, jti) so the caller can persist jti for rotation tracking."""
        tok, jti, _, _ = self._mint(user_id=user_id, role=role, kind="refresh")
        return tok, jti

    # --- decode ----------------------------------------------------------
    def decode(self, token: str, *, expected_type: TokenKind | None = None) -> TokenClaims:
        """Decode + validate a token. Raises ``TokenValidationError`` on any failure."""
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                issuer=self._issuer,
            )
        except JWTError as exc:
            raise TokenValidationError(f"invalid token: {exc}") from exc

        try:
            claims = TokenClaims(
                sub=str(payload["sub"]),
                role=payload["role"],
                jti=str(payload["jti"]),
                type=payload["type"],
                iat=datetime.fromtimestamp(int(payload["iat"]), tz=timezone.utc),
                exp=datetime.fromtimestamp(int(payload["exp"]), tz=timezone.utc),
                iss=str(payload["iss"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise TokenValidationError(f"malformed token payload: {exc}") from exc

        if expected_type is not None and claims.type != expected_type:
            raise TokenValidationError(
                f"expected token type {expected_type!r}, got {claims.type!r}"
            )
        return claims

    @property
    def access_ttl(self) -> int:
        return self._access_ttl

    @property
    def refresh_ttl(self) -> int:
        return self._refresh_ttl
