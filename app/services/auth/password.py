# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 2 - password hashing (bcrypt)
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Password hashing via bcrypt (configurable cost).

We use the raw ``bcrypt`` library directly - passlib adds a deprecation-warning
layer that is noisy on Python 3.14 and gives us nothing we actually need.
"""

from __future__ import annotations

import bcrypt


class PasswordService:
    """Bcrypt password hashing + verification."""

    def __init__(self, cost: int = 12) -> None:
        if not (10 <= cost <= 15):
            raise ValueError(f"bcrypt cost must be in [10, 15], got {cost}")
        self._cost = int(cost)

    def hash(self, password: str) -> str:
        """Hash a plaintext password with a random salt."""
        if not password:
            raise ValueError("password must be non-empty")
        # Bcrypt truncates silently at 72 bytes; refuse rather than silently accept.
        if len(password.encode("utf-8")) > 72:
            raise ValueError("password exceeds bcrypt 72-byte limit")
        salt = bcrypt.gensalt(rounds=self._cost)
        return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

    def verify(self, password: str, password_hash: str) -> bool:
        """Constant-time verification."""
        if not password_hash:
            return False
        try:
            return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
        except (ValueError, TypeError):
            return False

    @property
    def cost(self) -> int:
        return self._cost
