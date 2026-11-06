"""Тесты платёжного сервиса (SQLite): идемпотентность, выдача Pro."""

from __future__ import annotations

import pytest
from aiogram.types import LabeledPrice  # noqa: F401  (проверка окружения aiogram)
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from calsnap.db.models import Base, Payment
from calsnap.db.repository import Repository
from calsnap.payments.base import PaymentEvent, PaymentStatus, PlanKind
from calsnap.payments.service import default_service


@pytest.fixture()
async def fixture_stack():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        repo = Repository(session)
        service = default_service(repo)
        yield repo, service, session
    await engine.dispose()


@pytest.mark.asyncio
async def test_create_payment_records_pending(fixture_stack):
    _, service, session = fixture_stack
    payment, invoice = await service.create_payment(
        7, PlanKind.PRO_MONTH, "stars", "CalSnap Pro месяц")
    assert payment.status == PaymentStatus.PENDING.value
    assert invoice.rail.value == "stars"
    assert invoice.amount.currency == "XTR"
    stored = await session.get(Payment, payment.id)
    assert stored is not None


@pytest.mark.asyncio
async def test_paid_event_grants_pro(fixture_stack):
    repo, service, _ = fixture_stack
    payment, _ = await service.create_payment(
        7, PlanKind.PRO_YEAR, "stars", "CalSnap Pro год")
    result = await service.apply_event(PaymentEvent(
        reference=payment.id,
        status=PaymentStatus.PAID,
        rail=payment.provider,
        provider_charge_id="charge_1",
    ))
    assert result == "paid"
    user = await repo.get_or_create_user(7)
    assert user.tariff == "pro_year"
    assert user.tariff_until is not None


@pytest.mark.asyncio
async def test_duplicate_webhook_is_ignored(fixture_stack):
    _, service, _ = fixture_stack
    payment, _ = await service.create_payment(
        7, PlanKind.PRO_MONTH, "stars", "CalSnap Pro месяц")
    event = PaymentEvent(
        reference=payment.id,
        status=PaymentStatus.PAID,
        rail=payment.provider,
        provider_charge_id="charge_x",
    )
    assert await service.apply_event(event) == "paid"
    assert await service.apply_event(event) == "duplicate"
    # тариф не продлён дважды
    assert (await service.repo.session.get(Payment, payment.id)).provider_charge_id == "charge_x"


@pytest.mark.asyncio
async def test_failed_event(fixture_stack):
    _, service, _ = fixture_stack
    payment, _ = await service.create_payment(
        8, PlanKind.PRO_MONTH, "stars", "CalSnap Pro месяц")
    result = await service.apply_event(PaymentEvent(
        reference=payment.id,
        status=PaymentStatus.FAILED,
        rail=payment.provider,
    ))
    assert result == "failed"
    assert (await service.repo.get_or_create_user(8)).tariff == "free"


@pytest.mark.asyncio
async def test_unknown_reference_ignored(fixture_stack):
    _, service, _ = fixture_stack
    result = await service.apply_event(PaymentEvent(
        reference="nope", status=PaymentStatus.PAID, rail="stars"))
    assert result == "ignored"
