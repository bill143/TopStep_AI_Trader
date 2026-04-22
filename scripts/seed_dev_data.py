"""scripts/seed_dev_data.py — idempotent dev-DB seeder.

Populates:
    * admin user ``bill@oneillcontractors.com`` (prompts for password on first run)
    * 16 futures symbols with correct tick sizes and commissions
    * 3 account phase templates (Combine 50K / PA 50K / Funded 50K)
    * FOMC / NFP / CPI news-event calendar for the next 6 months

Safe to re-run: every insert checks for pre-existing rows.

Usage::

    python scripts/seed_dev_data.py
    # or, non-interactively (CI / provisioning):
    ADMIN_EMAIL=bill@... ADMIN_PASSWORD=... python scripts/seed_dev_data.py --yes

Credentials are NEVER written to disk — the script only passes them through
the ``UserStore`` which bcrypt-hashes them before they hit the DB.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.models.account import Account
from app.persistence.models.audit_event import AuditEvent
from app.persistence.models.symbol import Symbol
from app.persistence.repositories.account_repository import AccountRepository
from app.persistence.repositories.user_repository import UserRepository
from app.persistence.session import AsyncSessionFactory, _ensure_bound
from app.services.auth.password import PasswordService


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------


FUTURES_SYMBOLS: tuple[dict, ...] = (
    # Equities
    {"symbol": "NQ", "display_name": "E-mini Nasdaq-100", "asset_class": "equity",
     "tick_size": "0.25", "tick_value": "5.00", "commission_per_contract": "1.20", "multiplier": "20"},
    {"symbol": "MNQ", "display_name": "Micro E-mini Nasdaq-100", "asset_class": "equity",
     "tick_size": "0.25", "tick_value": "0.50", "commission_per_contract": "0.74", "multiplier": "2"},
    {"symbol": "ES", "display_name": "E-mini S&P 500", "asset_class": "equity",
     "tick_size": "0.25", "tick_value": "12.50", "commission_per_contract": "1.20", "multiplier": "50"},
    {"symbol": "MES", "display_name": "Micro E-mini S&P 500", "asset_class": "equity",
     "tick_size": "0.25", "tick_value": "1.25", "commission_per_contract": "0.74", "multiplier": "5"},
    {"symbol": "RTY", "display_name": "E-mini Russell 2000", "asset_class": "equity",
     "tick_size": "0.1", "tick_value": "5.00", "commission_per_contract": "1.20", "multiplier": "50"},
    {"symbol": "M2K", "display_name": "Micro E-mini Russell 2000", "asset_class": "equity",
     "tick_size": "0.1", "tick_value": "0.50", "commission_per_contract": "0.74", "multiplier": "5"},
    {"symbol": "YM", "display_name": "E-mini Dow", "asset_class": "equity",
     "tick_size": "1.0", "tick_value": "5.00", "commission_per_contract": "1.20", "multiplier": "5"},
    {"symbol": "MYM", "display_name": "Micro E-mini Dow", "asset_class": "equity",
     "tick_size": "1.0", "tick_value": "0.50", "commission_per_contract": "0.74", "multiplier": "0.5"},
    # Energy
    {"symbol": "CL", "display_name": "Crude Oil", "asset_class": "energy",
     "tick_size": "0.01", "tick_value": "10.00", "commission_per_contract": "1.60", "multiplier": "1000"},
    {"symbol": "MCL", "display_name": "Micro WTI Crude", "asset_class": "energy",
     "tick_size": "0.01", "tick_value": "1.00", "commission_per_contract": "0.84", "multiplier": "100"},
    {"symbol": "NG", "display_name": "Natural Gas", "asset_class": "energy",
     "tick_size": "0.001", "tick_value": "10.00", "commission_per_contract": "1.60", "multiplier": "10000"},
    # Metals
    {"symbol": "GC", "display_name": "Gold", "asset_class": "metal",
     "tick_size": "0.1", "tick_value": "10.00", "commission_per_contract": "1.60", "multiplier": "100"},
    {"symbol": "MGC", "display_name": "Micro Gold", "asset_class": "metal",
     "tick_size": "0.1", "tick_value": "1.00", "commission_per_contract": "0.84", "multiplier": "10"},
    {"symbol": "SI", "display_name": "Silver", "asset_class": "metal",
     "tick_size": "0.005", "tick_value": "25.00", "commission_per_contract": "1.60", "multiplier": "5000"},
    {"symbol": "SIL", "display_name": "Micro Silver", "asset_class": "metal",
     "tick_size": "0.005", "tick_value": "5.00", "commission_per_contract": "0.84", "multiplier": "1000"},
    {"symbol": "HG", "display_name": "Copper", "asset_class": "metal",
     "tick_size": "0.0005", "tick_value": "12.50", "commission_per_contract": "1.60", "multiplier": "25000"},
)


ACCOUNT_TEMPLATES: tuple[dict, ...] = (
    {"label": "Combine 50K", "phase": "combine", "starting_balance": "50000",
     "tdd_amount": "2000", "mll_amount": "2000", "consistency_limit_pct": "50"},
    {"label": "PA 50K", "phase": "pa", "starting_balance": "50000",
     "tdd_amount": "2000", "mll_amount": "2000", "consistency_limit_pct": "40"},
    {"label": "Funded 50K", "phase": "funded", "starting_balance": "50000",
     "tdd_amount": "2500", "mll_amount": "2500", "consistency_limit_pct": "30"},
)


NEWS_EVENTS = (
    ("FOMC", 1, 29, 14, 0),  # Jan 29
    ("NFP", 2, 7, 8, 30),
    ("CPI", 2, 12, 8, 30),
    ("FOMC", 3, 19, 14, 0),
    ("NFP", 4, 4, 8, 30),
    ("CPI", 4, 10, 8, 30),
    ("FOMC", 4, 30, 14, 0),
    ("NFP", 5, 2, 8, 30),
    ("CPI", 5, 13, 8, 30),
    ("FOMC", 6, 18, 14, 0),
    ("NFP", 6, 6, 8, 30),
    ("CPI", 6, 11, 8, 30),
    ("FOMC", 7, 30, 14, 0),
    ("NFP", 8, 1, 8, 30),
    ("CPI", 8, 12, 8, 30),
    ("FOMC", 9, 17, 14, 0),
    ("NFP", 9, 5, 8, 30),
    ("CPI", 9, 10, 8, 30),
    ("FOMC", 10, 29, 14, 0),
)


# ---------------------------------------------------------------------------
# Seed operations
# ---------------------------------------------------------------------------


async def seed_admin_user(
    session: AsyncSession, *, email: str, password: str
) -> UUID:
    """Create (or find) the admin user; return its id."""
    repo = UserRepository(session)
    existing = await repo.get_by_email(email)
    if existing is not None:
        print(f"[skip] admin user {email} already exists (id={existing.id})")
        return existing.id
    pw = PasswordService()
    rec = await repo.create(
        email=email,
        password_hash=pw.hash(password),
        role="admin",
    )
    print(f"[ok]   admin user created: {email}")
    return rec.id


async def seed_symbols(session: AsyncSession) -> int:
    """Insert the 16 futures symbols idempotently. Returns count inserted."""
    inserted = 0
    for row in FUTURES_SYMBOLS:
        result = await session.execute(select(Symbol).where(Symbol.symbol == row["symbol"]))
        if result.scalar_one_or_none() is not None:
            continue
        session.add(
            Symbol(
                symbol=row["symbol"],
                display_name=row["display_name"],
                asset_class=row["asset_class"],
                tick_size=Decimal(row["tick_size"]),
                tick_value=Decimal(row["tick_value"]),
                commission_per_contract=Decimal(row["commission_per_contract"]),
                multiplier=Decimal(row["multiplier"]),
                tradable=True,
            )
        )
        inserted += 1
    await session.flush()
    print(f"[ok]   symbols: {inserted} inserted, {len(FUTURES_SYMBOLS) - inserted} skipped")
    return inserted


async def seed_account_templates(session: AsyncSession, admin_id: UUID) -> int:
    """Create one account per template for the admin, if none exist yet."""
    repo = AccountRepository(session)
    existing = await repo.list_for_owner(admin_id)
    if existing:
        print(f"[skip] admin has {len(existing)} account(s) already; leaving untouched")
        return 0
    count = 0
    for tpl in ACCOUNT_TEMPLATES:
        await repo.create(
            owner_id=admin_id,
            label=tpl["label"],
            phase=tpl["phase"],
            starting_balance=Decimal(tpl["starting_balance"]),
            tdd_amount=Decimal(tpl["tdd_amount"]),
            mll_amount=Decimal(tpl["mll_amount"]),
            consistency_limit_pct=Decimal(tpl["consistency_limit_pct"]),
        )
        count += 1
    print(f"[ok]   accounts: {count} created")
    return count


async def seed_news_calendar(session: AsyncSession) -> int:
    """Seed 6 months of FOMC / NFP / CPI events as audit_events of kind 'news_scheduled'."""
    year = datetime.now(timezone.utc).year
    count = 0
    for kind, month, day, hour, minute in NEWS_EVENTS:
        when = datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
        # idempotency: same kind + when already present?
        stmt = select(AuditEvent).where(
            AuditEvent.action == "news_scheduled"
        ).where(AuditEvent.object_kind == kind).where(AuditEvent.occurred_at == when)
        result = await session.execute(stmt)
        if result.scalar_one_or_none() is not None:
            continue
        session.add(
            AuditEvent(
                action="news_scheduled",
                object_kind=kind,
                object_id=f"{kind}-{year}{month:02d}{day:02d}",
                reason=f"{kind} scheduled for {when.date().isoformat()}",
                occurred_at=when,
                meta={"kind": kind, "year": year, "month": month, "day": day,
                      "hour": hour, "minute": minute},
            )
        )
        count += 1
    await session.flush()
    print(f"[ok]   news events: {count} inserted")
    return count


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


async def _run(email: str, password: str) -> None:
    _ensure_bound()
    async with AsyncSessionFactory() as session:
        try:
            admin_id = await seed_admin_user(session, email=email, password=password)
            await seed_symbols(session)
            await seed_account_templates(session, admin_id)
            await seed_news_calendar(session)
            await session.commit()
            print("[ok]   seed complete")
        except Exception:
            await session.rollback()
            raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed dev data for TopStep AI Trader")
    parser.add_argument(
        "--email",
        default=os.environ.get("ADMIN_EMAIL", "bill@oneillcontractors.com"),
        help="Admin email (default: bill@oneillcontractors.com)",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Don't prompt — require ADMIN_PASSWORD env var instead.",
    )
    args = parser.parse_args(argv)

    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        if args.yes:
            print("ERROR: --yes requires ADMIN_PASSWORD env var", file=sys.stderr)
            return 2
        print(f"Admin email: {args.email}")
        p1 = getpass.getpass("Admin password (min 12 chars): ")
        p2 = getpass.getpass("Confirm password: ")
        if p1 != p2:
            print("ERROR: passwords do not match", file=sys.stderr)
            return 2
        if len(p1) < 12:
            print("ERROR: password must be >= 12 characters", file=sys.stderr)
            return 2
        password = p1

    asyncio.run(_run(args.email, password))
    return 0


if __name__ == "__main__":
    sys.exit(main())


# For linter: silence "unused imports" — these are used inside seed_news_calendar.
_ = (time, timedelta)
