"""Гонка выдачи Pro: параллельные вебхуки и повтор charge (аудит H-4).

Раньше apply_event делал read-then-write без блокировки: два вебхука
с одинаковым reference продлевали тариф дважды, один и тот же charge
мог быть применён к разным платежам. Тесты используют файловую БД,
чтобы разные сессии реально видели состояние друг друга (in-memory
SQLite дала бы каждой сессии свою базу).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.db.models import Base, Payment, User
from calsnap.db.repository import Repository
from calsnap.payments.base import PaymentEvent, PaymentStatus
from calsnap.payments.service import default_service


async def _stack(tmp_path, name="race.sqlite3"):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/{name}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        session.add(Payment(
            id="p600-1", user_id=600, provider="stars", sku="pro_month",
            amount_minor=0, currency="XTR",
            status=PaymentStatus.PENDING.value, created_at=datetime.now(UTC)))
        session.add(Payment(
            id="p600-2", user_id=600, provider="stars", sku="pro_month",
            amount_minor=0, currency="XTR",
            status=PaymentStatus.PENDING.value, created_at=datetime.now(UTC)))
        await session.commit()
    return engine, factory


def _event(reference: str, charge: str) -> PaymentEvent:
    return PaymentEvent(reference=reference, status=PaymentStatus.PAID,
                        rail="stars", provider_charge_id=charge)


async def _apply_and_commit(factory, event: PaymentEvent) -> str:
    async with factory() as session:
        # Тот же реестр, что и в проде: дефолт 2026-11-12 = только
        # stars (apply_event рейлами не пользуется, гонка - в БД).
        result = await default_service(Repository(session)).apply_event(event)
        await session.commit()
        return result


@pytest.mark.asyncio
async def test_concurrent_webhooks_extend_tariff_once(tmp_path):
    engine, factory = await _stack(tmp_path)
    try:
        # сессия B читает платёж ДО любой записи (застарелый snapshot)
        async with factory() as session_b:
            stale = await session_b.get(Payment, "p600-1")
            assert stale.status == PaymentStatus.PENDING.value

        # оба вебхука приходят одновременно; winner пишет charges a и b
        async def late():
            await asyncio.sleep(0)   # отдаём управление первому
            return await _apply_and_commit(factory, _event("p600-1", "charge_b"))

        results = await asyncio.gather(
            _apply_and_commit(factory, _event("p600-1", "charge_a")),
            late(),
        )
        assert sorted(results) == ["duplicate", "paid"]

        # тариф продлён ровно один раз (не два). SQLite хранит naive UTC.
        async with factory() as session:
            user = await session.get(User, 600)
            assert user is not None
            assert user.tariff == "pro_month"
            assert user.tariff_until is not None
            assert user.tariff_until <= datetime.now() + timedelta(days=40)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_same_charge_id_cannot_pay_two_invoices(tmp_path):
    engine, factory = await _stack(tmp_path, name="charge.sqlite3")
    try:
        assert await _apply_and_commit(factory, _event("p600-1", "charge_same")) == "paid"

        # тот же provider_charge_id на другой инвойс: уникальный индекс
        # не даёт применить его второй раз (аудит H-4)
        assert await _apply_and_commit(factory, _event("p600-2", "charge_same")) == "duplicate"

        async with factory() as session:
            p2 = await session.get(Payment, "p600-2")
            assert p2.status == PaymentStatus.PENDING.value
            user = await session.get(User, 600)
            # выдача ровно одна: месяц, а не два (SQLite отдаёт naive UTC)
            assert user.tariff_until is not None
            assert user.tariff_until <= datetime.now() + timedelta(days=40)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_sequential_duplicate_is_ignored(tmp_path):
    engine, factory = await _stack(tmp_path, name="seq.sqlite3")
    try:
        assert await _apply_and_commit(factory, _event("p600-1", "charge_seq")) == "paid"
        assert await _apply_and_commit(factory, _event("p600-1", "charge_seq")) == "duplicate"
    finally:
        await engine.dispose()
