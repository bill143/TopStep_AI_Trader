# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - AES-256-GCM API-key vault
# Author: TopStep AI Trader project - Date: 2026-04-21

"""AES-256-GCM API-key vault.

Encrypts broker credentials (Tradovate, Rithmic, NinjaTrader, TopStepX) at
rest. The **only** place the plaintext exists is a transient dict handed to
the execution layer at order-submit time. No logs, no metrics, no audit
entries ever contain plaintext creds.

Crypto specifics
----------------
* Algorithm: AES-256-GCM (authenticated encryption).
* Master key: 32 bytes, base64-encoded in env var ``MASTER_ENCRYPTION_KEY``.
* Nonce: fresh 12-byte random value per encryption (stored alongside).
* Auth tag: GCM tag, stored separately from the ciphertext for clarity in
  the DB schema (conceptually part of the AEAD output).
* Associated data: ``f"{account_id}:{broker}"`` is mixed into the AEAD tag,
  so a ciphertext decrypted against the wrong account/broker pair fails
  verification rather than silently returning wrong creds.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.contracts.vault import BrokerKind, EncryptedApiKey, StoreApiKeyRequest


class VaultDecryptionError(RuntimeError):
    """Raised when AEAD verification fails (wrong key, tampering, or mismatch)."""


@dataclass(frozen=True)
class DecryptedCredentials:
    """Transient credentials. Keep lifetime as short as possible."""

    broker: BrokerKind
    api_key: str
    api_secret: str | None


class ApiKeyVault:
    """AES-256-GCM vault for broker credentials.

    Parameters
    ----------
    master_key_b64:
        Base64-encoded 32-byte master key. Read from env; never logged.
    """

    NONCE_BYTES: int = 12

    def __init__(self, master_key_b64: str) -> None:
        key_raw = base64.b64decode(master_key_b64)
        if len(key_raw) != 32:
            raise ValueError(f"master key must decode to exactly 32 bytes, got {len(key_raw)}")
        self._aead = AESGCM(key_raw)

    # --- encrypt ---------------------------------------------------------
    @staticmethod
    def _aad(account_id: UUID, broker: BrokerKind) -> bytes:
        return f"{account_id}:{broker}".encode("utf-8")

    def encrypt(
        self,
        request: StoreApiKeyRequest,
        *,
        now: datetime | None = None,
    ) -> EncryptedApiKey:
        """Encrypt a plaintext credentials payload into an EncryptedApiKey record."""
        import os

        now = now or datetime.now(timezone.utc)
        nonce = os.urandom(self.NONCE_BYTES)
        payload = json.dumps(
            {
                "api_key": request.api_key.get_secret_value(),
                "api_secret": request.api_secret.get_secret_value() if request.api_secret else None,
            }
        ).encode("utf-8")

        aad = self._aad(request.account_id, request.broker)
        # AESGCM.encrypt returns ciphertext||tag concatenated. Split for storage clarity.
        ct_with_tag = self._aead.encrypt(nonce, payload, aad)
        # GCM tag is the trailing 16 bytes.
        tag = ct_with_tag[-16:]
        ciphertext = ct_with_tag[:-16]

        return EncryptedApiKey(
            id=uuid4(),
            account_id=request.account_id,
            broker=request.broker,
            label=request.label,
            nonce_b64=base64.b64encode(nonce).decode("ascii"),
            ciphertext_b64=base64.b64encode(ciphertext).decode("ascii"),
            auth_tag_b64=base64.b64encode(tag).decode("ascii"),
            created_at=now,
        )

    # --- decrypt ---------------------------------------------------------
    def decrypt(self, record: EncryptedApiKey) -> DecryptedCredentials:
        """Decrypt an ``EncryptedApiKey`` back to plaintext creds.

        Raises ``VaultDecryptionError`` on AEAD failure (wrong key, wrong
        account/broker binding, or tampering).
        """
        try:
            nonce = base64.b64decode(record.nonce_b64)
            ciphertext = base64.b64decode(record.ciphertext_b64)
            tag = base64.b64decode(record.auth_tag_b64)
        except Exception as exc:  # noqa: BLE001 - we re-raise as our own type
            raise VaultDecryptionError(f"malformed ciphertext envelope: {exc}") from exc

        if len(nonce) != self.NONCE_BYTES:
            raise VaultDecryptionError(f"nonce length {len(nonce)} != {self.NONCE_BYTES}")
        if len(tag) != 16:
            raise VaultDecryptionError(f"auth tag length {len(tag)} != 16")

        aad = self._aad(record.account_id, record.broker)
        try:
            plaintext = self._aead.decrypt(nonce, ciphertext + tag, aad)
        except Exception as exc:  # InvalidTag, etc.
            raise VaultDecryptionError("AEAD verification failed") from exc

        try:
            payload: dict[str, Any] = json.loads(plaintext.decode("utf-8"))
        except Exception as exc:
            raise VaultDecryptionError(f"decrypted payload is not valid JSON: {exc}") from exc

        return DecryptedCredentials(
            broker=record.broker,
            api_key=str(payload["api_key"]),
            api_secret=(str(payload["api_secret"]) if payload.get("api_secret") is not None else None),
        )

    def rotate(
        self,
        record: EncryptedApiKey,
        new_request: StoreApiKeyRequest,
        *,
        now: datetime | None = None,
    ) -> EncryptedApiKey:
        """Return a fresh EncryptedApiKey with ``rotated_at`` stamped.

        The new ``StoreApiKeyRequest`` must match the original account + broker.
        """
        if new_request.account_id != record.account_id:
            raise ValueError("rotate: account_id mismatch")
        if new_request.broker != record.broker:
            raise ValueError("rotate: broker mismatch")
        fresh = self.encrypt(new_request, now=now)
        return fresh.model_copy(update={"id": record.id, "rotated_at": fresh.created_at})
