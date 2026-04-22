# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - AES-256-GCM API-key vault tests
# Author: TopStep AI Trader project - Date: 2026-04-21

"""API-key vault tests - encryption, decryption, rotation, tamper detection."""

from __future__ import annotations

import base64
import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import SecretStr

from app.contracts.vault import StoreApiKeyRequest
from app.services.auth.vault import ApiKeyVault, VaultDecryptionError


def _master_key() -> str:
    return base64.b64encode(b"\x11" * 32).decode()


def _req(account_id=None, api_key="abc123", api_secret="sh-secret", broker="tradovate", label="prod") -> StoreApiKeyRequest:
    return StoreApiKeyRequest(
        broker=broker,  # type: ignore[arg-type]
        api_key=SecretStr(api_key),
        api_secret=SecretStr(api_secret) if api_secret is not None else None,
        account_id=account_id or uuid4(),
        label=label,
    )


class TestEncryptDecrypt:
    def test_round_trip(self):
        vault = ApiKeyVault(_master_key())
        record = vault.encrypt(_req())
        creds = vault.decrypt(record)
        assert creds.api_key == "abc123"
        assert creds.api_secret == "sh-secret"
        assert creds.broker == "tradovate"

    def test_no_secret_is_handled(self):
        vault = ApiKeyVault(_master_key())
        record = vault.encrypt(_req(api_secret=None))
        creds = vault.decrypt(record)
        assert creds.api_key == "abc123"
        assert creds.api_secret is None

    def test_different_nonces_per_encryption(self):
        vault = ApiKeyVault(_master_key())
        a = vault.encrypt(_req())
        b = vault.encrypt(_req())
        assert a.nonce_b64 != b.nonce_b64
        assert a.ciphertext_b64 != b.ciphertext_b64


class TestTamperDetection:
    def test_wrong_master_key_fails(self):
        v1 = ApiKeyVault(_master_key())
        v2 = ApiKeyVault(base64.b64encode(b"\x22" * 32).decode())
        record = v1.encrypt(_req())
        with pytest.raises(VaultDecryptionError):
            v2.decrypt(record)

    def test_tampered_ciphertext_fails(self):
        vault = ApiKeyVault(_master_key())
        record = vault.encrypt(_req())
        tampered = record.model_copy(update={"ciphertext_b64": base64.b64encode(b"\x00" * 10).decode()})
        with pytest.raises(VaultDecryptionError):
            vault.decrypt(tampered)

    def test_tampered_auth_tag_fails(self):
        vault = ApiKeyVault(_master_key())
        record = vault.encrypt(_req())
        tampered = record.model_copy(update={"auth_tag_b64": base64.b64encode(b"\x00" * 16).decode()})
        with pytest.raises(VaultDecryptionError):
            vault.decrypt(tampered)

    def test_wrong_account_id_fails(self):
        vault = ApiKeyVault(_master_key())
        record = vault.encrypt(_req())
        wrong = record.model_copy(update={"account_id": uuid4()})
        with pytest.raises(VaultDecryptionError):
            vault.decrypt(wrong)

    def test_wrong_broker_fails(self):
        vault = ApiKeyVault(_master_key())
        record = vault.encrypt(_req(broker="tradovate"))
        wrong = record.model_copy(update={"broker": "rithmic"})
        with pytest.raises(VaultDecryptionError):
            vault.decrypt(wrong)

    def test_short_nonce_fails(self):
        vault = ApiKeyVault(_master_key())
        record = vault.encrypt(_req())
        short = record.model_copy(update={"nonce_b64": base64.b64encode(b"\x00" * 4).decode()})
        with pytest.raises(VaultDecryptionError):
            vault.decrypt(short)

    def test_short_tag_fails(self):
        vault = ApiKeyVault(_master_key())
        record = vault.encrypt(_req())
        short = record.model_copy(update={"auth_tag_b64": base64.b64encode(b"\x00" * 4).decode()})
        with pytest.raises(VaultDecryptionError):
            vault.decrypt(short)

    def test_malformed_base64_fails(self):
        vault = ApiKeyVault(_master_key())
        record = vault.encrypt(_req())
        bad = record.model_copy(update={"ciphertext_b64": "!!!not-base64!!!"})
        with pytest.raises(VaultDecryptionError):
            vault.decrypt(bad)


class TestKeyValidation:
    def test_wrong_key_size(self):
        with pytest.raises(ValueError):
            ApiKeyVault(base64.b64encode(b"\x00" * 16).decode())


class TestRotation:
    def test_rotate_keeps_id_and_stamps_rotated_at(self):
        vault = ApiKeyVault(_master_key())
        original = vault.encrypt(_req())
        new = vault.rotate(original, _req(account_id=original.account_id, api_key="fresh"))
        assert new.id == original.id
        assert new.rotated_at is not None
        creds = vault.decrypt(new)
        assert creds.api_key == "fresh"

    def test_rotate_account_mismatch(self):
        vault = ApiKeyVault(_master_key())
        original = vault.encrypt(_req())
        with pytest.raises(ValueError):
            vault.rotate(original, _req())  # random account id

    def test_rotate_broker_mismatch(self):
        vault = ApiKeyVault(_master_key())
        original = vault.encrypt(_req(broker="tradovate"))
        with pytest.raises(ValueError):
            vault.rotate(original, _req(account_id=original.account_id, broker="rithmic"))
