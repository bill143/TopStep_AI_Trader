"""/api/notifications/* — notification configuration and test endpoint."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.services.api_gateway.auth_dep import require_user
from app.services.auth.stores import AuthUser
from app.services.notifications.service import (
    EventSeverity,
    EventType,
    NotificationConfig,
    NotificationEvent,
    NotificationService,
)

router = APIRouter()


class TestNotificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["email", "telegram", "discord", "all"] = "all"


class TestNotificationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    results: list[dict[str, str | bool | None]]
    any_success: bool


@router.post("/test", response_model=TestNotificationResponse)
async def test_notification(
    body: TestNotificationRequest,
    request: Request,
    user_and_role: tuple[AuthUser, str] = Depends(require_user),
) -> TestNotificationResponse:
    """Send a test notification to verify provider configuration.

    Reads the user's notification settings from /api/settings and dispatches
    a test event through the selected provider(s).
    """
    user, role = user_and_role

    # Load user's notification config from the settings store
    from app.services.api_gateway.routers.settings_router import _user_settings

    user_settings = _user_settings.get(user.id)
    if not user_settings:
        raise HTTPException(
            status_code=400,
            detail="No settings configured. Visit /settings to configure notification providers.",
        )

    notif_prefs = user_settings["settings"].get("notifications", {})

    # Build config, filtering by requested provider
    config = NotificationConfig(
        email_enabled=notif_prefs.get("email_enabled", False) and body.provider in ("email", "all"),
        email_address=notif_prefs.get("email_address"),
        sendgrid_api_key=notif_prefs.get("sendgrid_api_key"),
        telegram_enabled=notif_prefs.get("telegram_enabled", False) and body.provider in ("telegram", "all"),
        telegram_bot_token=notif_prefs.get("telegram_bot_token"),
        telegram_chat_id=notif_prefs.get("telegram_chat_id"),
        discord_enabled=notif_prefs.get("discord_enabled", False) and body.provider in ("discord", "all"),
        discord_webhook_url=notif_prefs.get("discord_webhook_url"),
    )

    svc = NotificationService(config)
    event = NotificationEvent(
        type=EventType.SYSTEM_ALERT,
        severity=EventSeverity.INFO,
        title="Test Notification",
        message="This is a test notification from TopStep AI Trader. If you see this, your provider is configured correctly.",
        meta={"triggered_by": str(user.id), "provider_filter": body.provider},
    )

    result = await svc.dispatch(event)
    await svc.close()

    return TestNotificationResponse(
        results=[
            {"provider": p.provider, "success": p.success, "error": p.error}
            for p in result.providers
        ],
        any_success=result.any_success,
    )
