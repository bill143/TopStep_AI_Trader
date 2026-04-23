"""Inter-service data contracts.

Every service-to-service payload validates through a Pydantic v2 model here.
If a contract isn't in this module, it's not allowed across the wire.
"""

from app.contracts.agents import AgentDecision, AgentRole, DebateTranscript
from app.contracts.ml import (
    KronosForecastRequest,
    KronosMetricsResponse,
    KronosPrediction,
)
from app.contracts.auth import (
    LoginCredentials,
    MfaEnrollment,
    RefreshRequest,
    RegisterCredentials,
    TokenPair,
    UserPublic,
    UserRole,
)
from app.contracts.orders import (
    Fill,
    OrderIntent,
    OrderSource,
    OrderStatus,
    Position,
)
from app.contracts.risk import PreTradeVerdict, RiskSnapshot, TopStepPhase
from app.contracts.vault import (
    BrokerKind,
    EncryptedApiKey,
    StoreApiKeyRequest,
)

__all__ = [
    "AgentDecision",
    "AgentRole",
    "BrokerKind",
    "KronosForecastRequest",
    "KronosMetricsResponse",
    "KronosPrediction",
    "DebateTranscript",
    "EncryptedApiKey",
    "Fill",
    "LoginCredentials",
    "MfaEnrollment",
    "OrderIntent",
    "OrderSource",
    "OrderStatus",
    "Position",
    "PreTradeVerdict",
    "RefreshRequest",
    "RegisterCredentials",
    "RiskSnapshot",
    "StoreApiKeyRequest",
    "TokenPair",
    "TopStepPhase",
    "UserPublic",
    "UserRole",
]
