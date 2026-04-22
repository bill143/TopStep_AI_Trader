"""ApiKeyEncrypted — AES-256-GCM-encrypted broker credentials.

Plaintext NEVER stored. The vault service reads ciphertext + nonce + auth_tag
from this table and returns transient ``DecryptedCredentials`` only at order
submission time.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.persistence.models.base import Base, TimestampMixin


if TYPE_CHECKING:
    from app.persistence.models.account import Account


BrokerKindEnum = SAEnum("tradovate", "rithmic", "ninjatrader", "topstepx", name="broker_kind")


class ApiKeyEncrypted(Base, TimestampMixin):
    __tablename__ = "api_keys_encrypted"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    broker: Mapped[str] = mapped_column(BrokerKindEnum, nullable=False, index=True)
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nonce_b64: Mapped[str] = mapped_column(String(32), nullable=False)
    ciphertext_b64: Mapped[str] = mapped_column(String(4096), nullable=False)
    auth_tag_b64: Mapped[str] = mapped_column(String(32), nullable=False)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    account: Mapped["Account"] = relationship(back_populates="api_keys")
