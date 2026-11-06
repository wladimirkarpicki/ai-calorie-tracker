"""Отладка reconcile: печать шагов применения платежа."""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker  # noqa: E402

from calsnap.db.models import Base, Payment  # noqa: E402
from calsnap.payments import reconcile  # noqa: E402
from calsnap.payments.base import PlanKind, PaymentStatus  # noqa: E402
from calsnap.payments.cryptomus import CryptomusRail  # noqa: E402
from calsnap.payments.service import PaymentService  # noqa: E402


def make_response(status: str, is_final: bool, order_id: str) -> dict:
    return {"result": {"status": status, "is_final": is_final,
                       "order_id": order_id, "txid": "tx_reconcile"}}


async def main() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    old = datetime.now(UTC) - timedelta(minutes=10)

    reconcile.CryptomusRail.fetch_payment_details = (
        lambda self, ref: make_response("paid", True, ref))
    reconcile.default_service = (
        lambda repo: PaymentService(repo, {"crypto": CryptomusRail()}))

    async with factory() as session:
        session.add(Payment(id="p9-abc", user_id=9, provider="crypto",
                            sku=PlanKind.PRO_MONTH.value,
                            status="pending", created_at=old))
        await session.commit()

    stats = await reconcile.reconcile_once(factory)
    print("stats:", stats)

    async with factory() as session:
        from sqlalchemy import select

        payment = (await session.execute(
            select(Payment).where(Payment.id == "p9-abc"))).scalar_one()
        print("payment.status:", payment.status)
        print("payment.sku:", payment.sku, "provider:", payment.provider)

        from calsnap.db.models import User

        users = (await session.execute(select(User))).scalars().all()
        for user in users:
            print(f"user {user.id}: tariff={user.tariff!r}, "
                  f"until={user.tariff_until}")
        if not users:
            print("no users created at all!")


if __name__ == "__main__":
    asyncio.run(main())
