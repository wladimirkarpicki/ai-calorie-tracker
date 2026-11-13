"""Сервис платежей: создание, верификация, выдача Pro.

Идемпотентность: (rail, reference) уникальны; повторное paid-событие
для уже оплаченного reference игнорируется. Все операции проходят
через репозиторий, поэтому транзакционны.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

from calsnap.db.models import Payment
from calsnap.db.repository import Repository
from calsnap.payments.base import (
    Invoice,
    PaymentEvent,
    PaymentRail,
    PaymentStatus,
    PlanKind,
)
from calsnap.payments.stars import StarsRail


class PaymentError(RuntimeError):
    pass


class PaymentService:
    def __init__(self, repo: Repository, rails: dict[str, PaymentRail]) -> None:
        self.repo = repo
        self.rails = rails

    async def create_payment(self, user_id: int, plan: PlanKind,
                             rail_kind: str,
                             description: str) -> tuple[Payment, Invoice]:
        rail = self.rails.get(rail_kind)
        if rail is None:
            raise PaymentError(f"rail {rail_kind} not configured")
        reference = f"p{user_id}-{int(datetime.now(UTC).timestamp() * 1000)}"
        payment = Payment(
            id=reference,
            user_id=user_id,
            provider=rail_kind,
            sku=plan.value,
            amount_minor=0,
            currency="XTR" if rail_kind == "stars" else "USD",
            status=PaymentStatus.PENDING.value,
            created_at=datetime.now(UTC),
        )
        self.repo.session.add(payment)
        await self.repo.session.flush()
        invoice = await rail.create_invoice(reference, plan, description=description)
        # rail-данные (memo, jetton-кошелёк, сумма) сохраняем для
        # последующей верификации в цепочке.
        payload = invoice.payload or {}
        payment.memo = payload.get("memo")
        payment.chain_wallet = payload.get("wallet")
        payment.chain_amount_units = payload.get("amount_units")
        payment.chain_master = payload.get("master")
        payment.amount_minor = invoice.amount.amount_minor
        await self.repo.session.flush()
        return payment, invoice

    async def verify_ton_payment(self, payment_id: str) -> str:
        """Проверка TON-платежа в цепочке. paid | duplicate | pending |
        not_found | wrong_amount | error."""
        from calsnap.payments.base import PaymentEvent, PaymentStatus
        from calsnap.payments.ton import TonInvoice
        from calsnap.payments.ton_verify import (
            VerifyResult,
        )

        payment = await self.repo.session.get(Payment, payment_id)
        if payment is None:
            return "ignored"
        if payment.status == PaymentStatus.PAID.value:
            return "duplicate"
        verifier = self._ton_verifier()
        if verifier is None:
            return "error"
        invoice = TonInvoice(
            reference=payment.id,
            memo=payment.memo or "",
            master=payment.chain_master or "",
            wallet_address=payment.chain_wallet or "",
            amount_usd="",
            amount_units=int(payment.chain_amount_units or 0),
            expires_at=0,
        )
        since = int(payment.created_at.timestamp()) - 300
        verification = await verifier.verify(invoice, since_ts=since)
        if verification.result == VerifyResult.PAID:
            return await self.apply_event(PaymentEvent(
                reference=payment.id,
                status=PaymentStatus.PAID,
                rail="ton",
                provider_charge_id=verification.tx_hash,
                payload={"amount_units": verification.amount_units},
            ))
        if verification.result == VerifyResult.WRONG_AMOUNT:
            # неверная сумма: платёж закрываем сразу, иначе он вечно
            # висит pending и его перепровяет каждый cron
            payment.status = PaymentStatus.FAILED.value
            payment.provider_charge_id = verification.tx_hash or None
            await self.repo.session.flush()
            return "wrong_amount"
        return verification.result.value

    def _ton_verifier(self):
        import os

        if not self.rails.get("ton"):
            return None
        from calsnap.payments.ton_verify import TonPaymentVerifier
        from calsnap.payments.tonapi import TonapiClient

        rail = self.rails["ton"]
        client = TonapiClient(api_key=os.getenv("TONAPI_KEY", ""))
        return TonPaymentVerifier(client, frozenset({rail.master}))

    async def apply_event(self, event: PaymentEvent) -> str:
        """Обработать событие: вернуть 'paid', 'duplicate' или 'ignored'."""
        from sqlalchemy import update
        from sqlalchemy.exc import IntegrityError

        payment = await self.repo.session.get(Payment, event.reference)
        if payment is None:
            return "ignored"
        if payment.status == PaymentStatus.PAID.value:
            return "duplicate"          # идемпотентность вебхука
        if event.status != PaymentStatus.PAID:
            payment.status = PaymentStatus.FAILED.value
            await self.repo.session.flush()
            return "failed"
        # Атомарный переход в paid: гонка параллельных вебхуков
        # решается на уровне БД (rowcount), а уникальный индекс
        # provider_charge_id не даст применить один charge дважды
        # (аудит H-4: раньше read-then-write без блокировки, тариф
        # продлевался на каждый параллельный вебхук).
        try:
            result = await self.repo.session.execute(
                update(Payment)
                .where(Payment.id == event.reference,
                       Payment.status != PaymentStatus.PAID.value)
                .values(status=PaymentStatus.PAID.value,
                        provider_charge_id=event.provider_charge_id,
                        paid_at=datetime.now(UTC)))
            await self.repo.session.flush()
        except IntegrityError:
            # тот же provider_charge_id уже применён: это дубль провайдера
            await self.repo.session.rollback()
            return "duplicate"
        if result.rowcount != 1:
            # строку успел перевести в paid другой вебхук: дубль
            return "duplicate"
        # Core-UPDATE не трогает ORM-объект в identity map: обновляем
        # представление, чтобы вызывающий код видел charge и paid_at.
        await self.repo.session.refresh(payment)
        await self.repo.log_event(payment.user_id, "paid", meta=payment.sku)
        await self._grant_pro(payment.user_id, payment.sku)
        await self.repo.session.flush()
        return "paid"

    async def _grant_pro(self, user_id: int, sku: str) -> None:
        user = await self.repo.get_or_create_user(user_id)
        months = 12 if sku == PlanKind.PRO_YEAR.value else 1
        now = datetime.now(UTC)
        base = max(user.tariff_until or now, now)
        user.tariff = PlanKind.PRO_YEAR.value if months == 12 else PlanKind.PRO_MONTH.value
        user.tariff_until = base + timedelta(days=31 * months)
        await self.repo.session.flush()


def flag_enabled(name: str) -> bool:
    """Явный флаг включения рейла: '1', 'true' или 'yes' (без пробелов)."""
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes")


def default_service(repo: Repository) -> PaymentService:
    """Стандартный набор рейлов (решение 2026-11-12, карточка t_83271a77,
    вопрос Q5, вариант a):

    - stars: единственный рейл по умолчанию. Цифровые товары внутри
      Telegram продаются только за Stars (Bot Developer ToS 6.2,
      docs/16 раздел 1);
    - ton: TON Connect USDT, по умолчанию ВЫКЛЮЧЕН. Включается явным
      флагом TON_ENABLE=1 (кошелёк приёма остаётся в
      TON_RECEIVING_WALLET): оплата криптой для резидентов РФ
      запрещена с 01.09.2026 (282-ФЗ, ст. 15.25 КоАП, docs/16
      раздел 7.2);
    - cryptomus: по умолчанию ВЫКЛЮЧЕН за флагом CRYPTOMUS_ENABLE=1:
      Великобритания ввела санкции против провайдера 08.10.2026
      (docs/17).

    С выключенными флагами create_payment с rail_kind 'ton'/'crypto'
    падает с PaymentError 'rail ... not configured', а эндпоинты этих
    рейлов не выполняют действий (409 в BFF).
    """
    rails: dict[str, PaymentRail] = {"stars": StarsRail()}
    if flag_enabled("TON_ENABLE"):
        from calsnap.payments.ton import TonConnectRail

        rails["ton"] = TonConnectRail(
            receiving_wallet=os.getenv("TON_RECEIVING_WALLET", ""))
    if flag_enabled("CRYPTOMUS_ENABLE"):
        from calsnap.payments.cryptomus import CryptomusRail

        rails["crypto"] = CryptomusRail()
    return PaymentService(repo, rails)
