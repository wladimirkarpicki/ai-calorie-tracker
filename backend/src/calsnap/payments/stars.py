"""Telegram Stars: основной рейл digital-подписок внутри бота.

Механика по Bot API: создание invoice с ценами в XTR
(payload = наш reference), pre_checkout_query подтверждается ботом,
successful_payment -> событие оплаты. Возвраты: refundStarPayment.
"""

from __future__ import annotations

from calsnap.payments.base import (
    Invoice,
    Money,
    PaymentEvent,
    PaymentStatus,
    PlanKind,
    RailKind,
    plan_amount_rub,
)

# Курс: разработчик получает 0,013 USD за звезду (docs/16), поэтому
# суммы в Stars считаем по фиксированным SKU, чтобы цена была стабильной.
STARS_PER_MONTH = 200   # около $2,60 при цене 0,013/звезда
STARS_PER_YEAR = 1700   # около $22; фактически около $19,99 по SKU


def stars_price(plan: PlanKind) -> Money:
    return Money(
        amount_minor=STARS_PER_MONTH if plan == PlanKind.PRO_MONTH else STARS_PER_YEAR,
        currency="XTR",
    )


class StarsRail:
    kind = RailKind.STARS

    async def create_invoice(self, reference: str, plan: PlanKind,
                             description: str) -> Invoice:
        price = stars_price(plan)
        return Invoice(
            rail=RailKind.STARS,
            reference=reference,
            amount=price,
            description=description,
            deep_link=f"https://t.me/calsnap_bot?start=pay_{reference}",
        )

    def verify_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent:
        # В Telegram хендлер сам строит successful_payment, здесь только
        # нормализация события (вебхук у Stars - это апдейт боту).
        import json

        data = json.loads(body or b"{}")
        reference = str(data.get("reference", ""))
        charge_id = str(data.get("telegram_payment_charge_id", ""))
        return PaymentEvent(
            reference=reference,
            status=PaymentStatus.PAID if charge_id else PaymentStatus.FAILED,
            rail=RailKind.STARS,
            provider_charge_id=charge_id,
            payload=data,
        )


def rub_equivalent(plan: PlanKind) -> Money:
    return plan_amount_rub(plan)
