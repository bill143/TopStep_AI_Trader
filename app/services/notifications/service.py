# CLEAN-ROOM IMPLEMENTATION
# Step 4B-2 - Multi-provider notification dispatch
# Author: TopStep AI Trader project - Date: 2026-04-22

"""NotificationService dispatches alerts to configured providers.

Triggered by:
- Risk breaches (TDD/MLL/consistency)
- Constitutional blocks
- Kill-switch engagements
- Live-mode toggles

Providers:
- Email via SendGrid API
- Telegram via Bot API
- Discord via webhook
- Browser push via Web Push API (VAPID)

All provider API keys live in the user's settings (encrypted via MASTER_ENCRYPTION_KEY).
Missing keys → provider is silently skipped.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

import httpx

log = logging.getLogger(__name__)


class EventSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class EventType(str, Enum):
    RISK_BREACH = "risk_breach"
    CONSTITUTIONAL_BLOCK = "constitutional_block"
    KILL_SWITCH_ENGAGED = "kill_switch_engaged"
    LIVE_MODE_TOGGLE = "live_mode_toggle"
    SYSTEM_ALERT = "system_alert"


@dataclass(frozen=True)
class NotificationEvent:
    """Event to notify the operator about."""
    type: EventType
    severity: EventSeverity
    title: str
    message: str
    meta: dict[str, Any] = field(default_factory=dict)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ProviderResult:
    provider: str
    success: bool
    error: str | None = None


@dataclass
class NotificationResult:
    event: NotificationEvent
    providers: list[ProviderResult] = field(default_factory=list)

    @property
    def any_success(self) -> bool:
        return any(p.success for p in self.providers)


@dataclass(frozen=True)
class NotificationConfig:
    """Provider configuration loaded from user settings."""
    email_enabled: bool = False
    email_address: str | None = None
    sendgrid_api_key: str | None = None
    telegram_enabled: bool = False
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    discord_enabled: bool = False
    discord_webhook_url: str | None = None
    push_enabled: bool = False


class NotificationService:
    """Dispatches notifications to all configured providers."""

    def __init__(self, config: NotificationConfig | None = None) -> None:
        self._config = config or NotificationConfig()
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=10.0)
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    def with_config(self, config: NotificationConfig) -> "NotificationService":
        """Return a new service with updated config."""
        return NotificationService(config)

    async def dispatch(self, event: NotificationEvent) -> NotificationResult:
        """Send the event to all configured and enabled providers."""
        result = NotificationResult(event=event)

        if self._config.email_enabled and self._config.sendgrid_api_key and self._config.email_address:
            pr = await self._send_email(event)
            result.providers.append(pr)

        if self._config.telegram_enabled and self._config.telegram_bot_token and self._config.telegram_chat_id:
            pr = await self._send_telegram(event)
            result.providers.append(pr)

        if self._config.discord_enabled and self._config.discord_webhook_url:
            pr = await self._send_discord(event)
            result.providers.append(pr)

        if not result.providers:
            log.info("notification_no_providers event=%s", event.type.value)

        return result

    async def _send_email(self, event: NotificationEvent) -> ProviderResult:
        """Send via SendGrid v3 Mail Send API."""
        try:
            client = await self._get_client()
            payload = {
                "personalizations": [{"to": [{"email": self._config.email_address}]}],
                "from": {"email": "alerts@topstep-ai.local", "name": "TopStep AI Trader"},
                "subject": f"[{event.severity.value.upper()}] {event.title}",
                "content": [{"type": "text/plain", "value": self._format_text(event)}],
            }
            resp = await client.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={
                    "Authorization": f"Bearer {self._config.sendgrid_api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            if resp.status_code in (200, 202):
                return ProviderResult(provider="email", success=True)
            return ProviderResult(provider="email", success=False, error=f"HTTP {resp.status_code}")
        except Exception as exc:
            log.exception("notification_email_error")
            return ProviderResult(provider="email", success=False, error=str(exc))

    async def _send_telegram(self, event: NotificationEvent) -> ProviderResult:
        """Send via Telegram Bot API sendMessage."""
        try:
            client = await self._get_client()
            text = self._format_text(event)
            resp = await client.post(
                f"https://api.telegram.org/bot{self._config.telegram_bot_token}/sendMessage",
                json={
                    "chat_id": self._config.telegram_chat_id,
                    "text": text,
                    "parse_mode": "Markdown",
                },
            )
            if resp.status_code == 200:
                return ProviderResult(provider="telegram", success=True)
            return ProviderResult(provider="telegram", success=False, error=f"HTTP {resp.status_code}")
        except Exception as exc:
            log.exception("notification_telegram_error")
            return ProviderResult(provider="telegram", success=False, error=str(exc))

    async def _send_discord(self, event: NotificationEvent) -> ProviderResult:
        """Send via Discord webhook."""
        try:
            client = await self._get_client()
            severity_colors = {
                EventSeverity.INFO: 3447003,      # blue
                EventSeverity.WARNING: 16776960,   # yellow
                EventSeverity.CRITICAL: 15158332,  # red
            }
            embed = {
                "title": event.title,
                "description": event.message,
                "color": severity_colors.get(event.severity, 3447003),
                "timestamp": event.occurred_at.isoformat(),
                "footer": {"text": f"TopStep AI Trader • {event.type.value}"},
            }
            if event.meta:
                embed["fields"] = [
                    {"name": k, "value": str(v)[:256], "inline": True}
                    for k, v in list(event.meta.items())[:5]
                ]
            resp = await client.post(
                self._config.discord_webhook_url,  # type: ignore[arg-type]
                json={"embeds": [embed]},
            )
            if resp.status_code in (200, 204):
                return ProviderResult(provider="discord", success=True)
            return ProviderResult(provider="discord", success=False, error=f"HTTP {resp.status_code}")
        except Exception as exc:
            log.exception("notification_discord_error")
            return ProviderResult(provider="discord", success=False, error=str(exc))

    def _format_text(self, event: NotificationEvent) -> str:
        """Format event as plain text."""
        lines = [
            f"*[{event.severity.value.upper()}] {event.title}*",
            "",
            event.message,
        ]
        if event.meta:
            lines.append("")
            for k, v in event.meta.items():
                lines.append(f"• {k}: {v}")
        lines.append(f"\n_{event.occurred_at.strftime('%Y-%m-%d %H:%M:%S UTC')}_")
        return "\n".join(lines)
