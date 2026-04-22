# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - API-key vault contracts
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Encrypted API-key vault contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

BrokerKind = Literal["tradovate", "rithmic", "ninjatrader", "topstepx"]


class StoreApiKeyRequest(BaseModel):
    """Client submits plaintext broker creds; the server encrypts and persists.

    The plaintext never leaves memory - immediately encrypted via
    AES-256-GCM and only the ciphertext + nonce + auth tag hits the DB.
    """

    model_config = ConfigDict(extra="forbid")

    broker: BrokerKind
    api_key: SecretStr
    api_secret: SecretStr | None = None
    account_id: UUID
    label: str | None = Field(default=None, max_length=64)


class EncryptedApiKey(BaseModel):
    """Persisted record - what the DB actually stores.

    The plaintext is NEVER present in this model. Decryption produces a
    transient ``dict[str, str]`` that lives in memory only while an order
    is being submitted.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    account_id: UUID
    broker: BrokerKind
    label: str | None = None
    nonce_b64: str
    ciphertext_b64: str
    auth_tag_b64: str
    created_at: datetime
    rotated_at: datetime | None = None
    last_used_at: datetime | None = None
