"""Сквозной тест платёжного пути TON: инвойс -> оплата -> Pro.

Верификатор ленивый: memo берём из реального созданного инвойса,
чтобы тест не зависел от генератора UUID в рейле.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.db.models import Base, Payment
from calsnap.db.repository import Repository
from calsnap.payments.base import PaymentStatus, PlanKind
from calsnap.payments.service import PaymentService
from calsnap.payments.ton import TonConnectRail
from calsnap.payments.ton_verify import TonPaymentVerifier

WALLET = "EQReceiving"


def fake_tx(memo: str, amount: int, final: bool = True) -> dict:
    body = {
        "utime": 1000,
        "hash": "txhash-pay-1",
        "out_msgs": [],
        "in_msg": {
            "opcode": "0x7362d09c",
            "amount": str(amount),
            "source": "EQSender",
            "forward_payload": {"value": memo},
        },
    }
    if final:
        body["now_finalized"] = True
    return body


class FakeTonapi:
    def __init__(self, tx: dict | None) -> None:
        self.tx = tx

    def account_transactions(self, account_id, since_ts=0):
        return [self.tx] if self.tx else []


def make_verifier(tx_builder):
    """tx_builder(memo, amount) -> dict | None, вызывается ленивно."""
    state = {}

    def factory():
        def build():
            payment = state.get("payment")
            if payment is None:
                return None
            return tx_builder(payment.memo,
                              payment.chain_amount_units or 0)

        class LazyTonapi:
            def account_transactions(self, account_id, since_ts=0):
                tx = LazyTonapi._cached
                return [tx] if tx else []

        return TonPaymentVerifier(_LazyClient(tx_builder),
                                 frozenset({WALLET, TonConnectRail(
                                     receiving_wallet=WALLET).master}))

    return factory, state


class _LazyClient:
    """Клиент tonapi, который отдаёт tx для последнего платежа."""

    def __init__(self, tx_builder) -> None:
        self.tx_builder = tx_builder
        self._payment = None

    def set_payment(self, payment) -> None:
        self._payment = payment

    def account_transactions(self, account_id, since_ts=0):
        if not self._payment:
            return []
        tx = self.tx_builder(self._payment.memo,
                             self._payment.chain_amount_units or 0)
        return [tx] if tx else []


class _VerifierFactory:
    def __init__(self, client, master) -> None:
        self.client = client
        self.master = master

    def __call__(self):
        return TonPaymentVerifier(self.client, frozenset({self.master}))


@pytest.fixture()
async def stack():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        repo = Repository(session)
        yield repo, session
    await engine.dispose()


async def _make_service(repo, tx_builder, tx_kwargs=None):
    """Сервис с ленивым верификатором, который знает реальный memo."""
    rail = TonConnectRail(
        receiving_wallet=WALLET,
        jetton_wallet_of=lambda owner: "EQJettonWalletOfOwner")
    tx_kwargs = tx_kwargs or {}

    def builder(memo, amount):
        return tx_builder(memo, amount, **tx_kwargs) \
            if tx_kwargs else tx_builder(memo, amount)

    client = _LazyClient(builder)
    service = PaymentService(repo, {"ton": rail})
    service._ton_verifier = _VerifierFactory(client, rail.master)
    return service, client


async def _register_payment(service, client, session, user_id, plan):
    payment, invoice = await service.create_payment(
        user_id, plan, "ton", "CalSnap Pro")
    await session.commit()
    refreshed = (await session.execute(
        select(Payment).where(Payment.id == payment.id))).scalar_one()
    client.set_payment(refreshed)
    return payment, invoice


@pytest.mark.asyncio
async def test_full_payment_path(stack):
    repo, session = stack
    service, client = await _make_service(repo, fake_tx)
    payment, invoice = await _register_payment(
        service, client, session, 555, PlanKind.PRO_MONTH)

    assert invoice.payload["wallet"] == "EQJettonWalletOfOwner"
    assert invoice.deep_link.startswith("ton://transfer/")

    outcome = await service.verify_ton_payment(payment.id)
    await session.commit()
    assert outcome == "paid", f"ожидали paid, получили {outcome}"

    user = await repo.get_or_create_user(555)
    assert user.tariff == "pro_month"
    refreshed = (await session.execute(
        select(Payment).where(Payment.id == payment.id))).scalar_one()
    assert refreshed.status == PaymentStatus.PAID.value
    assert refreshed.provider_charge_id == "txhash-pay-1"


@pytest.mark.asyncio
async def test_payment_idempotent_replay(stack):
    repo, session = stack
    service, client = await _make_service(repo, fake_tx)
    payment, _ = await _register_payment(
        service, client, session, 556, PlanKind.PRO_YEAR)

    first = await service.verify_ton_payment(payment.id)
    await session.commit()
    until_first = (await repo.get_or_create_user(556)).tariff_until
    second = await service.verify_ton_payment(payment.id)
    await session.commit()
    until_second = (await repo.get_or_create_user(556)).tariff_until

    assert first == "paid"
    assert second == "duplicate"
    assert until_first == until_second, "срок тарифа не должен сдвигаться"


@pytest.mark.asyncio
async def test_wrong_amount_does_not_activate(stack):
    repo, session = stack

    def wrong_tx(memo, amount):
        return fake_tx(memo, 100_000)      # 0.1 USDT вместо 2.99

    service, client = await _make_service(repo, wrong_tx)
    payment, _ = await _register_payment(
        service, client, session, 557, PlanKind.PRO_MONTH)
    outcome = await service.verify_ton_payment(payment.id)
    await session.commit()

    assert outcome == "wrong_amount"
    assert (await repo.get_or_create_user(557)).tariff == "free"
    refreshed = (await session.execute(
        select(Payment).where(Payment.id == payment.id))).scalar_one()
    assert refreshed.status == PaymentStatus.FAILED.value


@pytest.mark.asyncio
async def test_not_final_keeps_pending(stack):
    repo, session = stack
    service, client = await _make_service(repo, fake_tx,
                                          tx_kwargs={"final": False})
    payment, _ = await _register_payment(
        service, client, session, 558, PlanKind.PRO_MONTH)
    outcome = await service.verify_ton_payment(payment.id)
    await session.commit()

    assert outcome == "pending"
    assert (await repo.get_or_create_user(558)).tariff == "free"


@pytest.mark.asyncio
async def test_no_tx_returns_not_found(stack):
    repo, session = stack

    def never(memo, amount):
        return None

    service, client = await _make_service(repo, never)
    payment, _ = await _register_payment(
        service, client, session, 559, PlanKind.PRO_MONTH)
    assert await service.verify_ton_payment(payment.id) == "not_found"
