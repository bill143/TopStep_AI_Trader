# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - typed settings (env-driven, Pydantic-validated)
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Service-scoped settings.

Every service loads its own ``Settings`` class at startup. Required env vars
without sensible defaults cause the service to refuse to boot - fail-fast by
design. No secrets are baked in.
"""

from __future__ import annotations

import base64
import os
from enum import Enum
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class Environment(str, Enum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TEST = "test"


def _env(name: str, default: str | None = None, required: bool = False) -> str | None:
    """Read an env var. Raise on missing-required for fail-fast bootstraps."""
    v = os.environ.get(name, default)
    if required and (v is None or v == ""):
        raise ValueError(f"Required environment variable {name!r} is not set")
    return v


class BaseSettings(BaseModel):
    """Base class for service settings - immutable + strict.

    We read env vars explicitly (not via pydantic-settings) to keep the code
    dependency-free for the core audit trail.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")


class ApiGatewaySettings(BaseSettings):
    environment: Environment = Field(default=Environment.DEVELOPMENT)
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000, ge=1, le=65535)
    cors_allow_origins: tuple[str, ...] = Field(default=("http://localhost:3000",))
    docs_protected_in_prod: bool = True
    request_timeout_seconds: int = Field(default=30, gt=0)

    @classmethod
    def from_env(cls) -> "ApiGatewaySettings":
        return cls(
            environment=Environment(_env("ENVIRONMENT", "development") or "development"),
            host=_env("API_HOST", "0.0.0.0") or "0.0.0.0",
            port=int(_env("API_PORT", "8000") or "8000"),
            cors_allow_origins=tuple(
                (o.strip() for o in (_env("CORS_ALLOW_ORIGINS", "http://localhost:3000") or "").split(",") if o.strip())
            ),
            docs_protected_in_prod=(_env("DOCS_PROTECTED_IN_PROD", "true") or "true").lower() == "true",
            request_timeout_seconds=int(_env("API_REQUEST_TIMEOUT", "30") or "30"),
        )


class AuthSettings(BaseSettings):
    jwt_secret: SecretStr
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_ttl_seconds: int = Field(default=900, gt=0)  # 15 min
    refresh_token_ttl_seconds: int = Field(default=604800, gt=0)  # 7 days
    bcrypt_cost: int = Field(default=12, ge=10, le=15)
    master_encryption_key_b64: SecretStr
    """Master key for AES-256-GCM API-key vault. 32 bytes, base64-encoded."""

    @field_validator("master_encryption_key_b64")
    @classmethod
    def _validate_key_length(cls, v: SecretStr) -> SecretStr:
        raw = base64.b64decode(v.get_secret_value())
        if len(raw) != 32:
            raise ValueError(
                f"MASTER_ENCRYPTION_KEY must decode to exactly 32 bytes, got {len(raw)}"
            )
        return v

    @classmethod
    def from_env(cls) -> "AuthSettings":
        # ACCESS_TOKEN_TTL_SECONDS takes priority; fall back to
        # JWT_ACCESS_EXPIRY_MINUTES (converted to seconds) for compat with
        # the .env format documented in 40_auth_store_wiring.md.
        access_ttl_raw = _env("ACCESS_TOKEN_TTL_SECONDS")
        if access_ttl_raw:
            access_ttl = int(access_ttl_raw)
        else:
            minutes_raw = _env("JWT_ACCESS_EXPIRY_MINUTES")
            access_ttl = int(minutes_raw) * 60 if minutes_raw else 900

        refresh_ttl_raw = _env("REFRESH_TOKEN_TTL_SECONDS")
        if refresh_ttl_raw:
            refresh_ttl = int(refresh_ttl_raw)
        else:
            days_raw = _env("JWT_REFRESH_EXPIRY_DAYS")
            refresh_ttl = int(days_raw) * 86400 if days_raw else 604800

        return cls(
            jwt_secret=SecretStr(_env("JWT_SECRET", required=True) or ""),
            master_encryption_key_b64=SecretStr(_env("MASTER_ENCRYPTION_KEY", required=True) or ""),
            access_token_ttl_seconds=access_ttl,
            refresh_token_ttl_seconds=refresh_ttl,
            bcrypt_cost=int(_env("BCRYPT_COST", "12") or "12"),
        )


class DatabaseSettings(BaseSettings):
    url: SecretStr
    pool_size: int = Field(default=20, ge=1)
    max_overflow: int = Field(default=10, ge=0)
    pool_timeout_seconds: int = Field(default=30, gt=0)
    echo: bool = False

    @classmethod
    def from_env(cls) -> "DatabaseSettings":
        return cls(
            url=SecretStr(
                _env("DATABASE_URL",
                     "postgresql+asyncpg://topstep:topstep@localhost:5432/topstep_ai",
                     required=False) or ""
            ),
            pool_size=int(_env("DB_POOL_SIZE", "20") or "20"),
            max_overflow=int(_env("DB_MAX_OVERFLOW", "10") or "10"),
            pool_timeout_seconds=int(_env("DB_POOL_TIMEOUT", "30") or "30"),
            echo=(_env("DB_ECHO", "false") or "false").lower() == "true",
        )


class RedisSettings(BaseSettings):
    url: SecretStr
    stream_prefix: str = "topstep"
    rate_limit_prefix: str = "rl"

    @classmethod
    def from_env(cls) -> "RedisSettings":
        return cls(
            url=SecretStr(_env("REDIS_URL", "redis://localhost:6379/0") or "redis://localhost:6379/0"),
            stream_prefix=_env("REDIS_STREAM_PREFIX", "topstep") or "topstep",
            rate_limit_prefix=_env("REDIS_RATE_LIMIT_PREFIX", "rl") or "rl",
        )


class AgentServiceSettings(BaseSettings):
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    default_model: str = "claude-haiku-4-5-20251001"
    max_debate_rounds: int = Field(default=2, ge=1, le=5)
    token_budget_per_run: int = Field(default=60000, gt=0)
    memory_top_k: int = Field(default=6, gt=0)

    @classmethod
    def from_env(cls) -> "AgentServiceSettings":
        a = _env("ANTHROPIC_API_KEY")
        o = _env("OPENAI_API_KEY")
        return cls(
            anthropic_api_key=SecretStr(a) if a else None,
            openai_api_key=SecretStr(o) if o else None,
            default_model=_env("AGENT_DEFAULT_MODEL", "claude-haiku-4-5-20251001") or "claude-haiku-4-5-20251001",
            max_debate_rounds=int(_env("AGENT_MAX_DEBATE_ROUNDS", "2") or "2"),
            token_budget_per_run=int(_env("AGENT_TOKEN_BUDGET_PER_RUN", "60000") or "60000"),
            memory_top_k=int(_env("AGENT_MEMORY_TOP_K", "6") or "6"),
        )


class ObservabilitySettings(BaseSettings):
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = True
    sentry_dsn: SecretStr | None = None
    otlp_endpoint: str | None = None

    @classmethod
    def from_env(cls) -> "ObservabilitySettings":
        dsn = _env("SENTRY_DSN")
        return cls(
            log_level=(_env("LOG_LEVEL", "INFO") or "INFO").upper(),  # type: ignore[arg-type]
            log_json=(_env("LOG_JSON", "true") or "true").lower() == "true",
            sentry_dsn=SecretStr(dsn) if dsn else None,
            otlp_endpoint=_env("OTLP_ENDPOINT") or None,
        )


class RootSettings(BaseSettings):
    api_gateway: ApiGatewaySettings
    auth: AuthSettings
    database: DatabaseSettings
    redis: RedisSettings
    agents: AgentServiceSettings
    observability: ObservabilitySettings


@lru_cache(maxsize=1)
def get_root_settings() -> RootSettings:
    """Load + cache all settings at first call. Fails fast on missing env vars."""
    return RootSettings(
        api_gateway=ApiGatewaySettings.from_env(),
        auth=AuthSettings.from_env(),
        database=DatabaseSettings.from_env(),
        redis=RedisSettings.from_env(),
        agents=AgentServiceSettings.from_env(),
        observability=ObservabilitySettings.from_env(),
    )
