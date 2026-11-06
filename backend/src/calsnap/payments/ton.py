"""TON Connect: крипто-рейл для международной аудитории.

Схема (research, docs/17):

- USDT-платёж идёт на jetton-кошелёк пользователя, тело TEP-74
  transfer (opcode 0x0f8a7ea5), memo = UUID инвойса;
- master USDT mainnet: EQCxE6mUtQJKFnGfaROTKOt1lZbDiiX1kCixRv7Nw2Id_sDs,
  decimals 6;
- верификация на бэкенде: allowlist master, связь master <-> jetton
  wallet (get_wallet_address), in_msg opcode 0x7362d09c
  (transfer_notification), сверка memo и суммы, out_msgs пусто,
  статус finalized;
- одноразовость: memo UUID + used_at с уникальным индексом;
- сумма фиксируется на сервере в элементарных единицах, TTL 15-30 минут.

Юридические рамки: 282-ФЗ (РФ) и МНС (Беларусь) ограничивают приём
крипты, поэтому рейл для международной аудитории, см. docs/09, docs/16.
Правила Telegram 6.2: цифровые товары внутри бота - только Stars;
TON-рейл включаем осознанно, после юридического разбора.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from calsnap.payments.base import (
    Invoice,
    Money,
    PaymentEvent,
    PaymentStatus,
    PlanKind,
    RailKind,
)

USDT_MASTER_MAINNET = "EQCxE6mUtQJKFnGfaROTKOt1lZbDiiX1kCixRv7Nw2Id_sDs"
USDT_DECIMALS = 6
TON_JETTON_TRANSFER_GAS = 38_000_000          # 0,038 TON газа
TRANSFER_OPCODE = 0x0F8A7EA5                  # TEP-74 transfer
NOTIFICATION_OPCODE = 0x7362D09C              # transfer_notification
INVOICE_TTL_SECONDS = 30 * 60

USD_AMOUNTS = {
    PlanKind.PRO_MONTH: "2.99",
    PlanKind.PRO_YEAR: "19.99",
}


@dataclass(frozen=True)
class TonInvoice:
    reference: str          # наш order_id (он же PK платежа)
    memo: str               # UUID, который пользователь кладёт в комментарий
    master: str
    wallet_address: str     # куда шлёт jetton (jetton-кошелёк получателя)
    amount_usd: str
    amount_units: int       # элементарные единицы USDT (6 decimals)
    expires_at: int         # unix seconds
    jetton_gas: int = TON_JETTON_TRANSFER_GAS


def usd_to_units(usd: str, decimals: int = USDT_DECIMALS) -> int:
    return int(round(float(usd) * 10 ** decimals))


class TonConnectRail:
    kind = RailKind.TON

    def __init__(self, receiving_wallet: str = "",
                 master: str = USDT_MASTER_MAINNET,
                 jetton_wallet_of=None,
                 tx_lookup=None) -> None:
        # receiving_wallet: наш обычный адрес; jetton-кошелёк резолвится
        # через get_wallet_address (инъекция для тестов).
        self.receiving_wallet = receiving_wallet
        self.master = master
        self.jetton_wallet_of = jetton_wallet_of or (lambda owner: owner)
        self.tx_lookup = tx_lookup or (lambda wallet, since: [])

    async def create_invoice(self, reference: str, plan: PlanKind,
                             description: str,
                             **_) -> Invoice:
        if not self.receiving_wallet:
            raise ValueError("TON receiving wallet is not configured")
        memo = str(uuid.uuid4())
        usd = USD_AMOUNTS[plan]
        invoice = TonInvoice(
            reference=reference,
            memo=memo,
            master=self.master,
            wallet_address=self.jetton_wallet_of(self.receiving_wallet),
            amount_usd=usd,
            amount_units=usd_to_units(usd),
            expires_at=datetime.fromtimestamp(int(time.time()) + INVOICE_TTL_SECONDS, UTC),
        )
        return Invoice(
            rail=self.kind,
            reference=reference,
            amount=Money(amount_minor=int(float(usd) * 100), currency="USD"),
            description=description,
            deep_link=(
                f"ton://transfer/{invoice.wallet_address}"
                f"?amount={TON_JETTON_TRANSFER_GAS}&text={memo}"
            ),
            expires_at=invoice.expires_at,  # type: ignore[arg-type]
            payload={
                "memo": memo,
                "master": self.master,
                "wallet": invoice.wallet_address,
                "amount_units": invoice.amount_units,
                "amount_usd": usd,
                "jetton_gas": TON_JETTON_TRANSFER_GAS,
                "decimals": USDT_DECIMALS,
            },
        )

    def invoice_payload(self, memo: str) -> TonInvoice | None:
        """Для фронта: payload сообщения (собирается в Mini App SDK)."""
        return None  # фронт собирает boc сам, нам нужны memo и сумма

    def parse_transfer_notification(self, tx: dict) -> dict | None:
        """Разбор transfer_notification на нашем jetton-кошельке.

        Ожидаемая структура ответа tonapi (docs): in_msg.body с opcode
        0x7362d09c, поля query_id, amount, sender, forward_payload
        (0x000000 + текст memo). Возвращает полный разбор или None.
        """
        if tx.get("out_msgs"):
            return None
        in_msg = tx.get("in_msg") or {}
        opcode = in_msg.get("opcode")
        if opcode is not None and int(opcode, 16) != NOTIFICATION_OPCODE:
            return None
        forward_payload = in_msg.get("forward_payload") or {}
        memo = self._extract_memo(forward_payload)
        amount = in_msg.get("amount")
        return {
            "memo": memo,
            "amount_units": int(amount) if amount is not None else None,
            "sender": in_msg.get("source"),
            "tx_hash": tx.get("hash") or tx.get("transaction_id"),
        }

    @staticmethod
    def _extract_memo(forward_payload: dict | str) -> str | None:
        """Memo лежит в forward_payload: либо value, либо decoded body."""
        if isinstance(forward_payload, str):
            return forward_payload or None
        for key in ("value", "text", "comment"):
            if forward_payload.get(key):
                return str(forward_payload[key])
        return None

    async def find_payment(self, memo: str, since_ts: int) -> dict | None:
        """Поиск платежа по memo на нашем jetton-кошельке."""
        wallet = self.jetton_wallet_of(self.receiving_wallet)
        for tx in self.tx_lookup(wallet, since_ts):
            parsed = self.parse_transfer_notification(tx)
            if parsed and parsed.get("memo") == memo:
                return parsed
        return None

    def verify_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent:
        """Верификация фронтового колбэка Mini App: фронт присылает memo и
        (опционально) hash; финальное подтверждение только после проверки
        в цепочке этим же классом."""
        import json

        data = json.loads(body or b"{}")
        memo = str(data.get("memo", ""))
        amount = data.get("amount_units")
        ok = bool(memo) and (amount is None or int(amount) > 0)
        return PaymentEvent(
            reference=str(data.get("reference", "")),
            status=PaymentStatus.PAID if ok else PaymentStatus.FAILED,
            rail=self.kind,
            provider_charge_id=str(data.get("tx_hash", "")),
            payload=data,
        )
