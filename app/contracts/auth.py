# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - auth data contracts
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Auth-related request / response contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

UserRole = Literal["admin", "trader", "viewer"]


class RegisterCredentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=256)
    role: UserRole = "trader"


class LoginCredentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr
    mfa_code: str | None = Field(default=None, pattern=r"^[0-9]{6}$")


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: SecretStr


class TokenPair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_seconds: int = Field(gt=0)


class UserPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    email: EmailStr
    role: UserRole
    mfa_enabled: bool
    created_at: datetime
    last_login_at: datetime | None = None


class MfaEnrollment(BaseModel):
    """Return envelope for enrolling MFA - client QR-encodes the URI."""

    model_config = ConfigDict(extra="forbid")

    secret_base32: str
    otpauth_uri: str
