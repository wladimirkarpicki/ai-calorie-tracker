"""Удаление аккаунта по 152-ФЗ: /delete_me (аудит H-2, docs/23).

Раньше request_delete ставил только is_blocked=True, а еда, вес и
профиль оставались в БД, и get_or_create_user игнорировал флаг.
Тест проверяет: контент удаляется, строка пользователя обезличивается,
платежи сохраняются как учёт, повторный контакт = чистый аккаунт.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.core.digest import Digest, DigestItem
from calsnap.db.models import Base, Payment
from calsnap.db.repository import Repository
from calsnap.payments.base import PaymentEvent, PaymentStatus
from calsnap.payments.service import PaymentService


def _digest() -> Digest:
    return Digest(
        dish="плов", total_grams=300.0, confidence=0.8,
        items=(DigestItem(name="плов", grams=300.0, confidence=0.8),))


@pytest.fixture()
async def repo(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/del.sqlite3")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield Repository(session)
    await engine.dispose()


async def _seed(repo: Repository) -> None:
    await repo.set_profile(500, sex="male", birth_year=1990, height_cm=180,
                           weight_kg=80, activity="light", goal="maintain")
    await repo.save_meal_from_digest(500, _digest(), "test")
    await repo.add_weight(500, 80.0)
    service = PaymentService(repo, {"stars": object()})
    repo.session.add(Payment(
        id="p500-1", user_id=500, provider="stars", sku="pro_month",
        amount_minor=0, currency="XTR", status=PaymentStatus.PENDING.value,
        created_at=datetime.now(UTC)))
    await repo.session.flush()
    result = await service.apply_event(PaymentEvent(
        reference="p500-1", status=PaymentStatus.PAID,
        rail="stars", provider_charge_id="charge_500"))
    assert result == "paid"


async def test_request_delete_wipes_content_and_anonymizes(repo):
    await _seed(repo)
    user_before = await repo.get_or_create_user(500)
    assert user_before.norm_kcal  # профиль заполнен
    assert (await repo.weight_points(500))

    await repo.request_delete(500)

    # строка обезличена, но платежи сохранены как учёт. Читаем СРАЗУ
    # после удаления: любой payload вызывает get_or_create_user, а тот
    # законно поднимает обезличенный аккаунт заново (второй тест).
    from calsnap.db.models import User

    deleted = await repo.session.get(User, 500)
    assert deleted is not None
    assert deleted.is_blocked is True
    assert deleted.sex is None
    assert deleted.weight_kg is None
    assert deleted.norm_kcal is None
    assert deleted.tariff == "free"

    # контент удалён
    assert await repo.weight_points(500) == []
    payload = await repo.today_payload(500, "ru")
    assert payload["meals"] == []
    payment = await repo.session.get(Payment, "p500-1")
    assert payment is not None
    assert payment.provider_charge_id == "charge_500"


async def test_contact_after_delete_starts_clean(repo):
    await _seed(repo)
    await repo.request_delete(500)
    user = await repo.get_or_create_user(500, lang="en", tz="Europe/Berlin")
    assert user.is_blocked is False
    assert user.lang == "en"
    assert user.tariff == "free"
    assert user.norm_kcal is None
    assert (await repo.today_payload(500, "ru"))["meals"] == []
