# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - settings validation tests
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Settings validation tests - fail-fast on missing / bad env vars."""

from __future__ import annotations

import base64

import pytest

from app.settings.base import (
    ApiGatewaySettings,
    AuthSettings,
    Environment,
    get_root_settings,
)


class TestApiGatewaySettings:
    def test_defaults(self, monkeypatch):
        for k in ("ENVIRONMENT", "API_HOST", "API_PORT", "CORS_ALLOW_ORIGINS",
                  "DOCS_PROTECTED_IN_PROD", "API_REQUEST_TIMEOUT"):
            monkeypatch.delenv(k, raising=False)
        s = ApiGatewaySettings.from_env()
        assert s.environment is Environment.DEVELOPMENT
        assert s.port == 8000
        assert "http://localhost:3000" in s.cors_allow_origins

    def test_cors_parses_csv(self, monkeypatch):
        monkeypatch.setenv("CORS_ALLOW_ORIGINS", "https://a.example,https://b.example")
        s = ApiGatewaySettings.from_env()
        assert set(s.cors_allow_origins) == {"https://a.example", "https://b.example"}


class TestAuthSettings:
    def test_requires_jwt_secret(self, monkeypatch):
        monkeypatch.delenv("JWT_SECRET", raising=False)
        monkeypatch.setenv("MASTER_ENCRYPTION_KEY", base64.b64encode(b"\x01" * 32).decode())
        with pytest.raises(ValueError):
            AuthSettings.from_env()

    def test_requires_master_key(self, monkeypatch):
        monkeypatch.setenv("JWT_SECRET", "x" * 64)
        monkeypatch.delenv("MASTER_ENCRYPTION_KEY", raising=False)
        with pytest.raises(ValueError):
            AuthSettings.from_env()

    def test_rejects_bad_master_key_length(self, monkeypatch):
        monkeypatch.setenv("JWT_SECRET", "x" * 64)
        monkeypatch.setenv("MASTER_ENCRYPTION_KEY", base64.b64encode(b"\x01" * 16).decode())
        with pytest.raises(Exception):  # ValidationError or ValueError
            AuthSettings.from_env()

    def test_happy_path(self, monkeypatch):
        monkeypatch.setenv("JWT_SECRET", "x" * 64)
        monkeypatch.setenv("MASTER_ENCRYPTION_KEY", base64.b64encode(b"\x01" * 32).decode())
        s = AuthSettings.from_env()
        assert s.access_token_ttl_seconds == 900


class TestRootSettings:
    def test_cached_root_loads(self, monkeypatch):
        monkeypatch.setenv("JWT_SECRET", "x" * 64)
        monkeypatch.setenv("MASTER_ENCRYPTION_KEY", base64.b64encode(b"\x01" * 32).decode())
        get_root_settings.cache_clear()
        s = get_root_settings()
        assert s.api_gateway.environment is Environment.DEVELOPMENT
        assert s.auth.bcrypt_cost == 12
        assert s.redis.url.get_secret_value().startswith("redis://")
        get_root_settings.cache_clear()
