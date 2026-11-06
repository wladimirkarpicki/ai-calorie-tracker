"""Тесты TON-рейла: сумма, memo, разбор transfer_notification."""

from __future__ import annotations

from decimal import Decimal

import pytest

from calsnap.payments.base import PaymentStatus, PlanKind
from calsnap.payments.ton import (
    INVOICE_TTL_SECONDS,
    TON_JETTON_TRANSFER_GAS,
    USDT_DECIMALS,
    TonConnectRail,
    usd_to_units,
)


def test_usd_to_units():
    assert usd_to_units("2.99") == 2_990_000
    assert usd_to_units("19.99") == 19_990_000
    assert usd_to_units("0.01") == 10_000


@pytest.fixture()
def rail():
    return TonConnectRail(
        receiving_wallet="EQReceivingAddress",
        jetton_wallet_of=lambda owner: "EQJettonWalletOfReceiving",
    )


@pytest.mark.asyncio
async def test_invoice_creation(rail):
    invoice = await rail.create_invoice("p1-abc", PlanKind.PRO_MONTH,
                                        "CalSnap Pro month")
    assert invoice.rail.value == "ton"
    assert invoice.amount.currency == "USD"
    assert invoice.amount.major == Decimal("2.99")
    assert invoice.deep_link.startswith("ton://transfer/EQJettonWalletOfReceiving")
    assert f"amount={TON_JETTON_TRANSFER_GAS}" in invoice.deep_link
    assert invoice.reference == "p1-abc"


@pytest.mark.asyncio
async def test_invoice_requires_wallet():
    rail = TonConnectRail(receiving_wallet="")
    with pytest.raises(ValueError):
        await rail.create_invoice("p1-x", PlanKind.PRO_YEAR, "x")


def test_parse_transfer_notification_matches_memo():
    rail = TonConnectRail(receiving_wallet="EQReceivingAddress")
    memo = "11111111-2222-3333-4444-555555555555"
    tx = {
        "hash": "txhash1",
        "out_msgs": [],
        "in_msg": {
            "opcode": "0x7362d09c",
            "amount": str(usd_to_units("2.99")),
            "source": "EQSender",
            "forward_payload": {"value": memo},
        },
    }
    parsed = rail.parse_transfer_notification(tx)
    assert parsed is not None
    assert parsed["memo"] == memo
    assert parsed["amount_units"] == usd_to_units("2.99")
    assert parsed["tx_hash"] == "txhash1"


def test_out_msgs_payment_is_rejected():
    rail = TonConnectRail(receiving_wallet="EQReceivingAddress")
    tx = {
        "hash": "txhash2",
        "out_msgs": [{"destination": "EQOther"}],
        "in_msg": {"opcode": "0x7362d09c", "amount": "1",
                   "forward_payload": {"value": "memo-1"}},
    }
    assert rail.parse_transfer_notification(tx) is None


def test_wrong_opcode_rejected():
    rail = TonConnectRail(receiving_wallet="EQReceivingAddress")
    tx = {
        "out_msgs": [],
        "in_msg": {"opcode": "0x12345678", "amount": "1",
                   "forward_payload": {"value": "memo-1"}},
    }
    assert rail.parse_transfer_notification(tx) is None


def test_memo_mismatch_not_found():
    rail = TonConnectRail(
        receiving_wallet="EQReceivingAddress",
        tx_lookup=lambda wallet, since: [
            {"out_msgs": [], "hash": "h1",
             "in_msg": {"opcode": "0x7362d09c", "amount": "100",
                        "forward_payload": {"value": "other-memo"}}},
        ],
    )
    import asyncio

    found = asyncio.run(rail.find_payment("our-memo", since_ts=0))
    assert found is None


def test_webhook_ok_and_bad():
    rail = TonConnectRail(receiving_wallet="EQReceivingAddress")
    ok = rail.verify_webhook(
        b'{"reference":"p1-abc","memo":"uuid-1","tx_hash":"h"}', {})
    assert ok.status == PaymentStatus.PAID
    bad = rail.verify_webhook(b'{"reference":"p1-abc"}', {})
    assert bad.status == PaymentStatus.FAILED


def test_ttl_is_finite():
    assert INVOICE_TTL_SECONDS == 30 * 60
    assert USDT_DECIMALS == 6
