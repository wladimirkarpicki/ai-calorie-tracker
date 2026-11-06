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
            currency="XTR" if rail_kind == "stars" else "CRYPTO",
            status=PaymentStatus.PENDING.value,
            created_at=datetime.now(UTC),
        )
        self.repo.session.add(payment)
        await self.repo.session.flush()
        invoice = rail.create_invoice(reference, plan, description=description)
        return payment, invoice

    async def apply_event(self, event: PaymentEvent) -> str:
        """Обработать событие: вернуть 'paid', 'duplicate' или 'ignored'."""
        payment = await self.repo.session.get(Payment, event.reference)
        if payment is None:
            return "ignored"
        if payment.status == PaymentStatus.PAID.value:
            return "duplicate"          # идемпотентность вебхука
        if event.status != PaymentStatus.PAID:
            payment.status = PaymentStatus.FAILED.value
            await self.repo.session.flush()
            return "failed"
        payment.status = PaymentStatus.PAID.value
        payment.provider_charge_id = event.provider_charge_id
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


def default_service(repo: Repository) -> PaymentService:
    """Стандартный набор рейлов.

    - stars: единственный бесспорный рейл для digital внутри Telegram
      (ToS 6.2);
    - ton: TON Connect USDT для международной аудитории (согласие с
      разделом 7, никакого контрагента). Включается только при заданном
      TON_RECEIVING_WALLET, после юридической оценки (docs/17);
    - cryptomus оставлен за флагом с предупреждением: Великобритания
      ввела санкции против провайдера 08.10.2026 (docs/17), по умолчанию
      НЕ подключается.
    """
    rails: dict[str, PaymentRail] = {"stars": StarsRail()}
    if os.getenv("TON_RECEIVING_WALLET"):
        from calsnap.payments.ton import TonConnectRail

        rails["ton"] = TonConnectRail(
            receiving_wallet=os.environ["TON_RECEIVING_WALLET"])
    if os.getenv("CRYPTOMUS_ENABLE", "").lower() in ("1", "true", "yes"):
        from calsnap.payments.cryptomus import CryptomusRail

        rails["crypto"] = CryptomusRail()
    return PaymentService(repo, rails)
