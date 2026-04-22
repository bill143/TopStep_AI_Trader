"""Service-scoped Pydantic Settings — all env-driven, fail-fast on boot."""

from app.settings.base import (
    AgentServiceSettings,
    ApiGatewaySettings,
    AuthSettings,
    DatabaseSettings,
    Environment,
    ObservabilitySettings,
    RedisSettings,
    RootSettings,
    get_root_settings,
)

__all__ = [
    "AgentServiceSettings",
    "ApiGatewaySettings",
    "AuthSettings",
    "DatabaseSettings",
    "Environment",
    "ObservabilitySettings",
    "RedisSettings",
    "RootSettings",
    "get_root_settings",
]
