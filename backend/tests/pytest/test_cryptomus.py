"""Тесты крипто-рейла Cryptomus: подпись запроса и вебхука,
идемпотентность вебхука, выдача Pro на final paid."""

from __future__ import annotations

import base64
import hashlib
import json

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.db.models import Base
from calsnap.db.repository import Repository
from calsnap.payments.base import PlanKind
from calsnap.payments.cryptomus import (
    CryptomusRail,
    generate_reference,
    sign_request,
    verify_webhook,
)
from calsnap.payments.service import (
    PaymentError,
    PaymentService,
    default_service,
)

API_KEY = "test-payment-key"
WEBHOOK_KEY = "test-webhook-key"


def signed_webhook_body(reference: str, status: str = "paid",
                        is_final: bool = True, extra: dict | None = None) -> tuple[bytes, dict]:
    data = {
        "order_id": reference,
        "status": status,
        "is_final": is_final,
        "txid": "tx_123",
        "payment_amount_usd": "2.99",
        "merchant_amount": "2.93",
    }
    if extra:
        data.update(extra)
    body = json.dumps(data, separators=(",", ":")).encode()
    normalized = json.dumps(data, separators=(",", ":"))
    sign = hashlib.md5(base64.b64encode(normalized.encode()) +
                       WEBHOOK_KEY.encode()).hexdigest()
    return body, {"sign": sign}


def test_sign_request_matches_formula():
    body = json.dumps({"amount": "2.99", "currency": "USD"},
                      separators=(",", ":"))
    expected = hashlib.md5(base64.b64encode(body.encode()) +
                           API_KEY.encode()).hexdigest()
    assert sign_request(body, API_KEY) == expected


def test_webhook_signature_ok_and_bad():
    body, headers = signed_webhook_body("p1-abc")
    assert verify_webhook(body, WEBHOOK_KEY, headers["sign"])
    assert not verify_webhook(body, "wrong-key", headers["sign"])
    assert not verify_webhook(body, WEBHOOK_KEY, None)


@pytest.fixture()
async def stack():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        repo = Repository(session)
        rail = CryptomusRail(merchant_id="m", payment_api_key=API_KEY,
                            webhook_key=WEBHOOK_KEY)
        service = PaymentService(repo, {"crypto": rail})
        yield repo, service, session
    await engine.dispose()


@pytest.mark.asyncio
async def test_reference_format(stack):
    ref = generate_reference(42)
    assert ref.startswith("p42-")
    assert len(ref) <= 50
    assert ref.islower() or ref.replace("-", "").replace("_", "").isalnum()


@pytest.mark.asyncio
async def test_webhook_paid_grants_pro(stack):
    repo, service, session = stack
    reference = generate_reference(11)
    from datetime import UTC, datetime

    from calsnap.db.models import Payment

    session.add(Payment(id=reference, user_id=11, provider="crypto",
                        sku=PlanKind.PRO_MONTH.value, status="pending",
                        created_at=datetime.now(UTC)))
    await session.flush()

    body, headers = signed_webhook_body(reference)
    event = service.rails["crypto"].verify_webhook(body, headers)
    result = await service.apply_event(event)
    assert result == "paid"
    user = await repo.get_or_create_user(11)
    assert user.tariff == "pro_month"

    # повторная доставка того же вебхука: второй раз - duplicate
    again = await service.apply_event(event)
    assert again == "duplicate"


@pytest.mark.asyncio
async def test_webhook_confirm_check_does_not_grant(stack):
    repo, service, session = stack
    reference = generate_reference(12)
    from datetime import UTC, datetime

    from calsnap.db.models import Payment

    session.add(Payment(id=reference, user_id=12, provider="crypto",
                        sku=PlanKind.PRO_MONTH.value, status="pending",
                        created_at=datetime.now(UTC)))
    await session.flush()

    body, headers = signed_webhook_body(reference, status="confirm_check",
                                        is_final=False)
    event = service.rails["crypto"].verify_webhook(body, headers)
    result = await service.apply_event(event)
    assert result == "failed"
    user = await repo.get_or_create_user(12)
    assert user.tariff == "free"


@pytest.mark.asyncio
async def test_crypto_rail_off_by_default(stack, monkeypatch):
    """Решение 2026-11-12: без CRYPTOMUS_ENABLE рейла нет в реестре,
    create_payment падает с PaymentError."""
    repo, _, _ = stack
    monkeypatch.delenv("CRYPTOMUS_ENABLE", raising=False)
    service = default_service(repo)
    assert "crypto" not in service.rails
    with pytest.raises(PaymentError, match="not configured"):
        await service.create_payment(
            11, PlanKind.PRO_MONTH, "crypto", "CalSnap Pro месяц")
