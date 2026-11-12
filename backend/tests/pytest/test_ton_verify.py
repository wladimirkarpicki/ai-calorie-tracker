"""Тесты верификации TON-платежа: allowlist, memo, сумма, финальность."""

from __future__ import annotations

import pytest

from calsnap.payments.base import PlanKind
from calsnap.payments.ton import TonInvoice, usd_to_units
from calsnap.payments.ton_verify import (
    TonPaymentVerifier,
    VerifyResult,
    expected_units,
)
from calsnap.payments.tonapi import is_final, parse_notification

MASTER = "EQMasterUSDT"


def make_invoice(memo: str = "uuid-1",
                 units: int = usd_to_units("2.99")) -> TonInvoice:
    from datetime import UTC, datetime

    return TonInvoice(
        reference="p1-abc",
        memo=memo,
        master=MASTER,
        wallet_address="EQJettonWallet",
        amount_usd="2.99",
        amount_units=units,
        expires_at=datetime.now(UTC),
    )


def tx(memo: str, amount: int, final: bool = True,
       out_msgs: list | None = None, tx_hash: str = "tx1") -> dict:
    body = {
        "utime": 1000,
        "hash": tx_hash,
        "out_msgs": out_msgs or [],
        "in_msg": {
            "opcode": "0x7362d09c",
            "amount": amount,
            "source": "EQSender",
            "forward_payload": {"value": memo},
        },
    }
    if final:
        body["now_finalized"] = True
    return body


class FakeTonapi:
    def __init__(self, transactions: list[dict]) -> None:
        self.transactions = transactions

    def account_transactions(self, account_id: str, since_ts: int = 0):
        return self.transactions


@pytest.mark.asyncio
async def test_paid_final():
    invoice = make_invoice()
    verifier = TonPaymentVerifier(FakeTonapi([tx("uuid-1", usd_to_units("2.99"))]),
                                  frozenset({MASTER}))
    result = await verifier.verify(invoice, since_ts=0)
    assert result.result == VerifyResult.PAID
    assert result.tx_hash == "tx1"


@pytest.mark.asyncio
async def test_pending_not_finalized():
    invoice = make_invoice()
    verifier = TonPaymentVerifier(
        FakeTonapi([tx("uuid-1", usd_to_units("2.99"), final=False)]),
        frozenset({MASTER}))
    result = await verifier.verify(invoice, since_ts=0)
    assert result.result == VerifyResult.PENDING


@pytest.mark.asyncio
async def test_wrong_memo_not_found():
    invoice = make_invoice(memo="uuid-ours")
    verifier = TonPaymentVerifier(FakeTonapi([tx("uuid-other", 1)]),
                                  frozenset({MASTER}))
    result = await verifier.verify(invoice, since_ts=0)
    assert result.result == VerifyResult.NOT_FOUND


@pytest.mark.asyncio
async def test_wrong_amount():
    invoice = make_invoice()
    verifier = TonPaymentVerifier(FakeTonapi([tx("uuid-1", 1000)]),
                                  frozenset({MASTER}))
    result = await verifier.verify(invoice, since_ts=0)
    assert result.result == VerifyResult.WRONG_AMOUNT


@pytest.mark.asyncio
async def test_allowlist_rejects_fake_jetton():
    invoice = make_invoice()
    verifier = TonPaymentVerifier(FakeTonapi([tx("uuid-1", usd_to_units("2.99"))]),
                                  frozenset({"EQOtherMaster"}))
    result = await verifier.verify(invoice, since_ts=0)
    assert result.result == VerifyResult.ERROR


@pytest.mark.asyncio
async def test_out_msgs_skipped():
    invoice = make_invoice()
    verifier = TonPaymentVerifier(
        FakeTonapi([tx("uuid-1", usd_to_units("2.99"),
                       out_msgs=[{"destination": "EQX"}])]),
        frozenset({MASTER}))
    result = await verifier.verify(invoice, since_ts=0)
    assert result.result == VerifyResult.NOT_FOUND


def test_expected_units():
    assert expected_units(PlanKind.PRO_MONTH) == 2_990_000
    assert expected_units(PlanKind.PRO_YEAR) == 19_990_000


def test_parse_notification_helpers():
    body = tx("memo-x", 5)
    parsed = parse_notification(body)
    assert parsed["memo"] == "memo-x"
    assert parsed["amount"] == 5
    assert is_final(body) is True
    assert is_final(tx("m", 5, final=False)) is False


@pytest.mark.parametrize("flag,expected", [
    (None, False),
    ("1", True),
    ("true", True),
])
def test_ton_rail_flag_gates_registry(monkeypatch, flag, expected):
    """Решение 2026-11-12: ton-рейл в реестре только при TON_ENABLE."""
    from calsnap.payments.service import default_service

    monkeypatch.delenv("TON_ENABLE", raising=False)
    if flag is not None:
        monkeypatch.setenv("TON_ENABLE", flag)
    # default_service репозиторий только хранит: реестр строится по флагам.
    service = default_service(object())
    assert ("ton" in service.rails) is expected
