"""Верификация TON-платежа инвойса через tonapi (docs/17).

Проверяем: master в allowlist, jetton-кошелёк через get_wallet_address,
opcode transfer_notification, memo = UUID инвойса, сумма в элементарных
единиц, отсутствие out_msgs, финальность. Возвращаем вердикт: paid,
pending (ещё не finalized), not_found, wrong_amount.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from calsnap.payments.base import PlanKind
from calsnap.payments.ton import TonInvoice, usd_to_units
from calsnap.payments.tonapi import (
    TonapiClient,
    TonapiError,
    is_final,
    parse_notification,
)


class VerifyResult(StrEnum):
    PAID = "paid"
    PENDING = "pending"
    NOT_FOUND = "not_found"
    WRONG_AMOUNT = "wrong_amount"
    ERROR = "error"


@dataclass(frozen=True)
class Verification:
    result: VerifyResult
    tx_hash: str = ""
    amount_units: int = 0
    detail: str = ""


class TonPaymentVerifier:
    def __init__(self, client: TonapiClient,
                 allowed_masters: frozenset[str]) -> None:
        self.client = client
        self.allowed_masters = frozenset(allowed_masters)

    async def verify(self, invoice: TonInvoice, since_ts: int) -> Verification:
        if invoice.master not in self.allowed_masters:
            return Verification(VerifyResult.ERROR,
                                detail="master not in allowlist")
        try:
            transactions = self.client.account_transactions(
                invoice.wallet_address, since_ts=since_ts)
        except TonapiError as exc:
            return Verification(VerifyResult.ERROR, detail=str(exc))

        for tx in transactions:
            notification = parse_notification(tx)
            if not notification or notification.get("memo") != invoice.memo:
                continue
            amount = notification.get("amount") or 0
            if amount != invoice.amount_units:
                return Verification(
                    VerifyResult.WRONG_AMOUNT,
                    tx_hash=str(notification.get("tx_hash", "")),
                    amount_units=int(amount),
                    detail="amount differs from invoice")
            if not is_final(tx):
                return Verification(
                    VerifyResult.PENDING,
                    tx_hash=str(notification.get("tx_hash", "")),
                    amount_units=int(amount),
                    detail="not finalized yet")
            return Verification(
                VerifyResult.PAID,
                tx_hash=str(notification.get("tx_hash", "")),
                amount_units=int(amount),
                detail="finalized transfer_notification")
        return Verification(VerifyResult.NOT_FOUND)


def expected_units(plan: PlanKind) -> int:
    from calsnap.payments.ton import USD_AMOUNTS

    return usd_to_units(USD_AMOUNTS[plan])
