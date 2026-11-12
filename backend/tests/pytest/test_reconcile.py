"""Тесты cron-сверки платежей: повторная выдача не удваивается."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.db.models import Base, Payment
from calsnap.db.repository import Repository
from calsnap.payments import reconcile
from calsnap.payments.base import PlanKind
from calsnap.payments.cryptomus import CryptomusRail
from calsnap.payments.service import PaymentService


class FakeRail:
    payment_api_key = "test-key"


def make_response(status: str, is_final: bool, order_id: str) -> dict:
    return {"result": {"status": status, "is_final": is_final,
                       "order_id": order_id, "txid": "tx_reconcile"}}


@pytest.fixture()
async def stack(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        repo = Repository(session)
        old = datetime.now(UTC) - timedelta(minutes=10)
        session.add(Payment(id="p9-abc", user_id=9, provider="crypto",
                            sku=PlanKind.PRO_MONTH.value, status="pending",
                            created_at=old))
        await session.flush()
        yield repo, factory, session
    await engine.dispose()


@pytest.mark.asyncio
async def test_reconcile_grants_pro_once(stack, monkeypatch):
    repo, factory, _ = stack

    def fake_fetch_details(self, ref: str) -> dict:
        return make_response("paid", True, ref)

    monkeypatch.setattr(reconcile.CryptomusRail, "fetch_payment_details",
                        fake_fetch_details)
    monkeypatch.setattr(
        reconcile, "default_service",
        lambda repo: PaymentService(repo, {"crypto": CryptomusRail()}))

    stats = await reconcile.reconcile_once(factory)
    assert stats["checked"] == 1
    assert stats["paid"] == 1
    user = await repo.get_or_create_user(9)
    assert user.tariff == "pro_month"

    # повторный проход тот же платёж больше не pending
    stats2 = await reconcile.reconcile_once(factory)
    assert stats2["checked"] == 0


@pytest.mark.asyncio
async def test_reconcile_skips_when_crypto_flag_off(stack, monkeypatch):
    """Решение 2026-11-12: без CRYPTOMUS_ENABLE сверка не действует."""
    _, factory, _ = stack
    monkeypatch.delenv("CRYPTOMUS_ENABLE", raising=False)

    stats = await reconcile.reconcile_once(factory)
    assert stats["checked"] == 1
    assert stats["paid"] == 0
    assert stats["skipped"] == 1


def test_is_final_paid_helper():
    assert reconcile.is_final_paid({"status": "paid", "is_final": True})
    assert reconcile.is_final_paid({"status": "paid_over", "is_final": True})
    assert not reconcile.is_final_paid({"status": "confirm_check",
                                        "is_final": False})
    assert not reconcile.is_final_paid({"status": "paid", "is_final": False})
    assert not reconcile.is_final_paid({"status": "fail", "is_final": False})
