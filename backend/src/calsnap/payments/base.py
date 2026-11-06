"""Платёжный домен: единый контракт для рейлов (Stars, TON, шлюз).

Правила (docs/16):

- цифровые подписки внутри Telegram продаём через Stars (политика
  платформы);
- крипто-рейл (TON/USDT) включаем по решению заказчика для аудитории,
  у которой Stars недоступны;
- любая оплата идемпотентна: повторный вебхук не продлевает дважды;
- продление тарифа считается только после подтверждённого платежа.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class RailKind(StrEnum):
    STARS = "stars"
    TON = "ton"
    CRYPTO_GATEWAY = "crypto_gateway"


class PlanKind(StrEnum):
    PRO_MONTH = "pro_month"
    PRO_YEAR = "pro_year"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"


@dataclass(frozen=True)
class Money:
    amount_minor: int      # целые копейки/минорные единицы
    currency: str          # "RUB", "XTR", "TON", "USDT"

    @property
    def major(self) -> Decimal:
        return Decimal(self.amount_minor) / Decimal(100)


@dataclass(frozen=True)
class Invoice:
    rail: RailKind
    reference: str          # наш внутренний id платежа
    amount: Money
    description: str
    deep_link: str = ""     # ссылка/инвойс для оплаты
    expires_at: datetime | None = None
    payload: dict = field(default_factory=dict)  # rail-данные: memo, wallet...


@dataclass(frozen=True)
class PaymentEvent:
    reference: str
    status: PaymentStatus
    rail: RailKind
    provider_charge_id: str = ""
    payload: dict | None = None


class PaymentRail(ABC):
    kind: RailKind

    @abstractmethod
    async def create_invoice(self, reference: str, plan: PlanKind,
                             amount: Money, description: str) -> Invoice:
        """Создать платёж и вернуть инструкцию пользователю."""

    @abstractmethod
    def verify_webhook(self, body: bytes, headers: dict[str, str]) -> PaymentEvent:
        """Проверить подпись/секрет и вернуть событие оплаты."""


def plan_amount_rub(plan: PlanKind) -> Money:
    return Money(
        amount_minor=19900 if plan == PlanKind.PRO_MONTH else 149000,
        currency="RUB",
    )
