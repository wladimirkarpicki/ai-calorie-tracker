"""Тесты платёжного сервиса (SQLite): идемпотентность, выдача Pro."""

from __future__ import annotations

import pytest
from aiogram.types import LabeledPrice  # noqa: F401  (проверка окружения aiogram)
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.db.models import Base, Payment
from calsnap.db.repository import Repository
from calsnap.payments.base import PaymentEvent, PaymentStatus, PlanKind
from calsnap.payments.service import PaymentError, default_service


@pytest.fixture()
async def fixture_stack(monkeypatch):
    # Решение 2026-11-12 (карточка t_83271a77, Q5(a)): флаги рейлов
    # снимаем явно, чтобы набор не зависел от окружения машины.
    monkeypatch.delenv("TON_ENABLE", raising=False)
    monkeypatch.delenv("CRYPTOMUS_ENABLE", raising=False)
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


@pytest.mark.asyncio
async def test_default_rails_stars_only(fixture_stack, monkeypatch):
    """Дефолт решения 2026-11-12: реестр рейлов = только stars."""
    repo, _, _ = fixture_stack
    monkeypatch.delenv("TON_ENABLE", raising=False)
    monkeypatch.delenv("CRYPTOMUS_ENABLE", raising=False)
    service = default_service(repo)
    assert list(service.rails) == ["stars"]


@pytest.mark.asyncio
async def test_ton_and_crypto_fail_cleanly_without_flags(
        fixture_stack, monkeypatch):
    """Флаги выключены: create_payment падает с PaymentError, БД не трогает."""
    repo, _, _ = fixture_stack
    monkeypatch.delenv("TON_ENABLE", raising=False)
    monkeypatch.delenv("CRYPTOMUS_ENABLE", raising=False)
    service = default_service(repo)
    for rail_kind in ("ton", "crypto"):
        with pytest.raises(PaymentError, match="not configured"):
            await service.create_payment(
                7, PlanKind.PRO_MONTH, rail_kind, "CalSnap Pro месяц")


@pytest.mark.asyncio
async def test_flags_enable_extra_rails(fixture_stack, monkeypatch):
    """Флаг-on coverage: TON_ENABLE=1 и CRYPTOMUS_ENABLE=1 дают рейлы."""
    repo, _, _ = fixture_stack
    monkeypatch.setenv("TON_ENABLE", "1")
    monkeypatch.setenv("CRYPTOMUS_ENABLE", "1")
    service = default_service(repo)
    assert set(service.rails) == {"stars", "ton", "crypto"}
