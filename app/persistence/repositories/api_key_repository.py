"""ApiKeyRepository — encrypted broker credentials.

The repo NEVER sees plaintext. It stores and retrieves ``EncryptedApiKey``
records (contracts/vault.py) — decryption happens in ``ApiKeyVault`` at
order-submit time.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.vault import BrokerKind, EncryptedApiKey
from app.persistence.models.api_key import ApiKeyEncrypted


def _to_contract(row: ApiKeyEncrypted) -> EncryptedApiKey:
    return EncryptedApiKey(
        id=row.id,
        account_id=row.account_id,
        broker=row.broker,  # type: ignore[arg-type]
        label=row.label,
        nonce_b64=row.nonce_b64,
        ciphertext_b64=row.ciphertext_b64,
        auth_tag_b64=row.auth_tag_b64,
        created_at=row.created_at,
        rotated_at=row.rotated_at,
        last_used_at=row.last_used_at,
    )


class ApiKeyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def insert(self, rec: EncryptedApiKey) -> EncryptedApiKey:
        row = ApiKeyEncrypted(
            id=rec.id,
            account_id=rec.account_id,
            broker=rec.broker,
            label=rec.label,
            nonce_b64=rec.nonce_b64,
            ciphertext_b64=rec.ciphertext_b64,
            auth_tag_b64=rec.auth_tag_b64,
            rotated_at=rec.rotated_at,
            last_used_at=rec.last_used_at,
        )
        self._s.add(row)
        await self._s.flush()
        await self._s.refresh(row)
        return _to_contract(row)

    async def get_for_account(
        self, account_id: UUID, broker: BrokerKind
    ) -> EncryptedApiKey | None:
        result = await self._s.execute(
            select(ApiKeyEncrypted)
            .where(ApiKeyEncrypted.account_id == account_id)
            .where(ApiKeyEncrypted.broker == broker)
            .order_by(ApiKeyEncrypted.created_at.desc())
            .limit(1)
        )
        row = result.scalar_one_or_none()
        return _to_contract(row) if row else None

    async def list_for_account(self, account_id: UUID) -> list[EncryptedApiKey]:
        result = await self._s.execute(
            select(ApiKeyEncrypted).where(ApiKeyEncrypted.account_id == account_id)
        )
        return [_to_contract(r) for r in result.scalars().all()]

    async def rotate(self, rec: EncryptedApiKey) -> EncryptedApiKey:
        """Replace the ciphertext+nonce+tag on an existing row and stamp rotated_at."""
        await self._s.execute(
            update(ApiKeyEncrypted)
            .where(ApiKeyEncrypted.id == rec.id)
            .values(
                nonce_b64=rec.nonce_b64,
                ciphertext_b64=rec.ciphertext_b64,
                auth_tag_b64=rec.auth_tag_b64,
                rotated_at=rec.rotated_at or datetime.now(timezone.utc),
            )
        )
        return rec

    async def stamp_used(self, key_id: UUID) -> None:
        await self._s.execute(
            update(ApiKeyEncrypted)
            .where(ApiKeyEncrypted.id == key_id)
            .values(last_used_at=datetime.now(timezone.utc))
        )
