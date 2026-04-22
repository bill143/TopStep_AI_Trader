"""Async data-access repositories.

Every repository is constructed with an ``AsyncSession`` and exposes async
methods that return Pydantic domain records (``app.persistence.domain``) —
never SQLAlchemy model instances. This isolates the ORM from the service
layer.
"""

from app.persistence.repositories.account_repository import AccountRepository
from app.persistence.repositories.agent_decision_repository import AgentDecisionRepository
from app.persistence.repositories.agent_memory_repository import AgentMemoryRepository
from app.persistence.repositories.api_key_repository import ApiKeyRepository
from app.persistence.repositories.audit_event_repository import AuditEventRepository
from app.persistence.repositories.fill_repository import FillRepository
from app.persistence.repositories.market_data_repository import MarketDataRepository
from app.persistence.repositories.order_repository import OrderRepository
from app.persistence.repositories.pnl_repository import PnlRepository
from app.persistence.repositories.position_repository import PositionRepository
from app.persistence.repositories.risk_event_repository import RiskEventRepository
from app.persistence.repositories.session_repository import SessionRepository
from app.persistence.repositories.user_repository import UserRepository

__all__ = [
    "AccountRepository",
    "AgentDecisionRepository",
    "AgentMemoryRepository",
    "ApiKeyRepository",
    "AuditEventRepository",
    "FillRepository",
    "MarketDataRepository",
    "OrderRepository",
    "PnlRepository",
    "PositionRepository",
    "RiskEventRepository",
    "SessionRepository",
    "UserRepository",
]
