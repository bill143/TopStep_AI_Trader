"""/api/settings/* — user preferences and encrypted broker credentials."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.api_gateway.auth_dep import require_user
from app.services.auth.stores import AuthUser

router = APIRouter()


# ── Models ───────────────────────────────────────────────────────────────

class NotificationPrefs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_enabled: bool = False
    email_address: str | None = None
    telegram_enabled: bool = False
    telegram_bot_token: str | None = Field(default=None, description="TODO-BILL-TO-FILL")
    telegram_chat_id: str | None = None
    discord_enabled: bool = False
    discord_webhook_url: str | None = Field(default=None, description="TODO-BILL-TO-FILL")
    push_enabled: bool = False
    sendgrid_api_key: str | None = Field(default=None, description="TODO-BILL-TO-FILL")


class BrokerCredentials(BaseModel):
    """Broker credential fields — stored encrypted via MASTER_ENCRYPTION_KEY.
    Adapter implementations are PAPER-only in 4B-2; live wiring is 4B-3."""
    model_config = ConfigDict(extra="forbid")
    tradovate_username: str | None = None
    tradovate_password: str | None = None
    tradovate_app_id: str | None = None
    tradovate_app_version: str | None = None
    tradovate_cid: str | None = None
    tradovate_sec: str | None = None
    rithmic_username: str | None = None
    rithmic_password: str | None = None
    rithmic_server_url: str | None = None
    ninjatrader_path: str | None = None


class UserSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: Literal["dark", "light", "system"] = "dark"
    default_symbol: str = "ES"
    default_contracts: int = Field(default=1, ge=1, le=75)
    timezone: str = "America/Chicago"
    notifications: NotificationPrefs = Field(default_factory=NotificationPrefs)
    broker_credentials: BrokerCredentials = Field(default_factory=BrokerCredentials)


class SettingsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    settings: UserSettings
    updated_at: datetime


# ── In-memory store ──────────────────────────────────────────────────────

_user_settings: dict[UUID, dict] = {}


def reset_settings_store() -> None:
    _user_settings.clear()


def _encrypt_field(value: str | None, key_b64: str) -> str | None:
    """AES-256-GCM encrypt a credential field. Returns base64(nonce+ciphertext+tag)."""
    if not value:
        return None
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    import os

    key = base64.b64decode(key_b64)
    nonce = os.urandom(12)
    aes = AESGCM(key)
    ct = aes.encrypt(nonce, value.encode(), None)
    return base64.b64encode(nonce + ct).decode()


def _mask_credential(value: str | None) -> str | None:
    """Mask stored credentials for display."""
    if not value:
        return None
    return "••••••" + value[-4:] if len(value) > 4 else "••••"


@router.get("/", response_model=SettingsResponse)
async def get_settings(
    request: Request,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> SettingsResponse:
    user, _ = user_and_role
    rec = _user_settings.get(user.id)
    if not rec:
        now = datetime.now(timezone.utc)
        rec = {
            "user_id": user.id,
            "settings": UserSettings().model_dump(),
            "updated_at": now,
        }
        _user_settings[user.id] = rec

    # Mask credentials before returning
    settings = UserSettings(**rec["settings"])
    creds = settings.broker_credentials
    masked = BrokerCredentials(
        tradovate_username=creds.tradovate_username,
        tradovate_password=_mask_credential(creds.tradovate_password),
        tradovate_app_id=creds.tradovate_app_id,
        tradovate_app_version=creds.tradovate_app_version,
        tradovate_cid=_mask_credential(creds.tradovate_cid),
        tradovate_sec=_mask_credential(creds.tradovate_sec),
        rithmic_username=creds.rithmic_username,
        rithmic_password=_mask_credential(creds.rithmic_password),
        rithmic_server_url=creds.rithmic_server_url,
        ninjatrader_path=creds.ninjatrader_path,
    )
    display_settings = settings.model_copy(update={"broker_credentials": masked})

    return SettingsResponse(
        user_id=user.id,
        settings=display_settings,
        updated_at=rec["updated_at"],
    )


@router.put("/", response_model=SettingsResponse)
async def update_settings(
    body: UserSettings,
    request: Request,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> SettingsResponse:
    user, _ = user_and_role
    now = datetime.now(timezone.utc)

    # Encrypt sensitive broker credential fields
    master_key = request.app.state.settings.auth.master_encryption_key_b64.get_secret_value()
    creds = body.broker_credentials
    encrypted_creds = BrokerCredentials(
        tradovate_username=creds.tradovate_username,
        tradovate_password=_encrypt_field(creds.tradovate_password, master_key),
        tradovate_app_id=creds.tradovate_app_id,
        tradovate_app_version=creds.tradovate_app_version,
        tradovate_cid=_encrypt_field(creds.tradovate_cid, master_key),
        tradovate_sec=_encrypt_field(creds.tradovate_sec, master_key),
        rithmic_username=creds.rithmic_username,
        rithmic_password=_encrypt_field(creds.rithmic_password, master_key),
        rithmic_server_url=creds.rithmic_server_url,
        ninjatrader_path=creds.ninjatrader_path,
    )
    stored = body.model_copy(update={"broker_credentials": encrypted_creds})

    rec = {
        "user_id": user.id,
        "settings": stored.model_dump(),
        "updated_at": now,
    }
    _user_settings[user.id] = rec

    # Return masked version
    masked = BrokerCredentials(
        tradovate_username=creds.tradovate_username,
        tradovate_password=_mask_credential(creds.tradovate_password),
        tradovate_app_id=creds.tradovate_app_id,
        tradovate_app_version=creds.tradovate_app_version,
        tradovate_cid=_mask_credential(creds.tradovate_cid),
        tradovate_sec=_mask_credential(creds.tradovate_sec),
        rithmic_username=creds.rithmic_username,
        rithmic_password=_mask_credential(creds.rithmic_password),
        rithmic_server_url=creds.rithmic_server_url,
        ninjatrader_path=creds.ninjatrader_path,
    )
    display_settings = body.model_copy(update={"broker_credentials": masked})

    return SettingsResponse(
        user_id=user.id,
        settings=display_settings,
        updated_at=now,
    )
