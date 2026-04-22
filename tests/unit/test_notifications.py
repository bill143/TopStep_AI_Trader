# CLEAN-ROOM IMPLEMENTATION
# Step 4B-2 - Notification service tests
# Author: TopStep AI Trader project - Date: 2026-04-22

"""Tests for NotificationService: dispatch, provider selection, formatting."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.notifications.service import (
    EventSeverity,
    EventType,
    NotificationConfig,
    NotificationEvent,
    NotificationResult,
    NotificationService,
    ProviderResult,
)


def _event(severity: EventSeverity = EventSeverity.WARNING) -> NotificationEvent:
    return NotificationEvent(
        type=EventType.RISK_BREACH,
        severity=severity,
        title="TDD Breach Alert",
        message="Trailing drawdown headroom below $500.",
        meta={"headroom": "$432.50", "account": "50k-combine-001"},
    )


class TestNotificationService:
    @pytest.mark.asyncio
    async def test_no_providers_configured(self):
        svc = NotificationService(NotificationConfig())
        result = await svc.dispatch(_event())
        assert len(result.providers) == 0
        assert result.any_success is False

    @pytest.mark.asyncio
    async def test_email_dispatched_when_configured(self):
        config = NotificationConfig(
            email_enabled=True,
            email_address="bill@example.com",
            sendgrid_api_key="sg-test-key",
        )
        svc = NotificationService(config)

        # Mock httpx client
        mock_resp = MagicMock()
        mock_resp.status_code = 202
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        svc._client = mock_client

        result = await svc.dispatch(_event())
        assert len(result.providers) == 1
        assert result.providers[0].provider == "email"
        assert result.providers[0].success is True
        mock_client.post.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_telegram_dispatched_when_configured(self):
        config = NotificationConfig(
            telegram_enabled=True,
            telegram_bot_token="bot123:abc",
            telegram_chat_id="12345",
        )
        svc = NotificationService(config)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        svc._client = mock_client

        result = await svc.dispatch(_event())
        assert len(result.providers) == 1
        assert result.providers[0].provider == "telegram"
        assert result.providers[0].success is True

    @pytest.mark.asyncio
    async def test_discord_dispatched_when_configured(self):
        config = NotificationConfig(
            discord_enabled=True,
            discord_webhook_url="https://discord.com/api/webhooks/test",
        )
        svc = NotificationService(config)

        mock_resp = MagicMock()
        mock_resp.status_code = 204
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        svc._client = mock_client

        result = await svc.dispatch(_event())
        assert len(result.providers) == 1
        assert result.providers[0].provider == "discord"
        assert result.providers[0].success is True

    @pytest.mark.asyncio
    async def test_multiple_providers(self):
        config = NotificationConfig(
            email_enabled=True,
            email_address="bill@example.com",
            sendgrid_api_key="sg-key",
            telegram_enabled=True,
            telegram_bot_token="bot:tok",
            telegram_chat_id="123",
            discord_enabled=True,
            discord_webhook_url="https://discord.com/api/webhooks/test",
        )
        svc = NotificationService(config)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        svc._client = mock_client

        result = await svc.dispatch(_event())
        assert len(result.providers) == 3
        assert result.any_success is True
        providers = [p.provider for p in result.providers]
        assert "email" in providers
        assert "telegram" in providers
        assert "discord" in providers

    @pytest.mark.asyncio
    async def test_provider_failure_captured(self):
        config = NotificationConfig(
            telegram_enabled=True,
            telegram_bot_token="bad-token",
            telegram_chat_id="123",
        )
        svc = NotificationService(config)

        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        svc._client = mock_client

        result = await svc.dispatch(_event())
        assert len(result.providers) == 1
        assert result.providers[0].success is False
        assert "401" in (result.providers[0].error or "")

    @pytest.mark.asyncio
    async def test_provider_exception_captured(self):
        config = NotificationConfig(
            discord_enabled=True,
            discord_webhook_url="https://invalid.url",
        )
        svc = NotificationService(config)

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=ConnectionError("network down"))
        svc._client = mock_client

        result = await svc.dispatch(_event())
        assert len(result.providers) == 1
        assert result.providers[0].success is False
        assert "network down" in (result.providers[0].error or "")

    @pytest.mark.asyncio
    async def test_disabled_provider_skipped(self):
        config = NotificationConfig(
            email_enabled=False,
            email_address="bill@example.com",
            sendgrid_api_key="sg-key",
        )
        svc = NotificationService(config)
        result = await svc.dispatch(_event())
        assert len(result.providers) == 0

    @pytest.mark.asyncio
    async def test_missing_api_key_skipped(self):
        config = NotificationConfig(
            email_enabled=True,
            email_address="bill@example.com",
            sendgrid_api_key=None,  # missing!
        )
        svc = NotificationService(config)
        result = await svc.dispatch(_event())
        assert len(result.providers) == 0


class TestNotificationFormatting:
    def test_format_text(self):
        svc = NotificationService()
        text = svc._format_text(_event())
        assert "TDD Breach Alert" in text
        assert "WARNING" in text
        assert "headroom" in text
        assert "$432.50" in text

    def test_format_critical(self):
        svc = NotificationService()
        text = svc._format_text(_event(EventSeverity.CRITICAL))
        assert "CRITICAL" in text


class TestNotificationEvent:
    def test_event_types(self):
        for t in EventType:
            e = NotificationEvent(
                type=t,
                severity=EventSeverity.INFO,
                title="test",
                message="test",
            )
            assert e.type == t

    def test_event_meta_optional(self):
        e = NotificationEvent(
            type=EventType.SYSTEM_ALERT,
            severity=EventSeverity.INFO,
            title="test",
            message="test",
        )
        assert e.meta == {}
