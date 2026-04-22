# CLEAN-ROOM IMPLEMENTATION
# Pattern reference: Step 3 Phase 6 - Locust load test
# Author: TopStep AI Trader project - Date: 2026-04-21

"""Locust load-test scenario.

Run with (once the stack is up):

    locust -f tests/load/locustfile.py --headless -u 100 -r 10 -t 10m --host http://localhost:8000

The script exercises a mix of unauthenticated (health) and authenticated
(user lifecycle) paths. Each virtual user registers once, logs in, then
alternates `GET /auth/me` and `POST /auth/refresh` calls.
"""

from __future__ import annotations

import random
import string
from typing import Any

from locust import HttpUser, between, task


def _rand_email() -> str:
    tail = "".join(random.choices(string.ascii_lowercase + string.digits, k=10))
    return f"loadtest_{tail}@example.com"


class TopStepUser(HttpUser):
    """One virtual trader."""

    wait_time = between(1, 3)
    host = "http://localhost:8000"

    def on_start(self) -> None:
        self.email = _rand_email()
        self.password = "correct-horse-battery-staple"
        self.access_token: str | None = None
        self.refresh_token: str | None = None

        # Register
        self.client.post(
            "/auth/register",
            json={"email": self.email, "password": self.password, "role": "trader"},
            name="POST /auth/register",
        )
        # Login
        r = self.client.post(
            "/auth/login",
            json={"email": self.email, "password": self.password},
            name="POST /auth/login",
        )
        if r.status_code == 200:
            body: Any = r.json()
            self.access_token = body["access_token"]
            self.refresh_token = body["refresh_token"]

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"} if self.access_token else {}

    @task(10)
    def health_live(self) -> None:
        self.client.get("/health/live", name="GET /health/live")

    @task(5)
    def auth_me(self) -> None:
        self.client.get("/auth/me", headers=self._auth_headers(), name="GET /auth/me")

    @task(3)
    def refresh_tokens(self) -> None:
        if not self.refresh_token:
            return
        r = self.client.post(
            "/auth/refresh",
            json={"refresh_token": self.refresh_token},
            name="POST /auth/refresh",
        )
        if r.status_code == 200:
            body: Any = r.json()
            self.access_token = body["access_token"]
            self.refresh_token = body["refresh_token"]

    @task(1)
    def health_deep(self) -> None:
        self.client.get("/health/deep", name="GET /health/deep")
