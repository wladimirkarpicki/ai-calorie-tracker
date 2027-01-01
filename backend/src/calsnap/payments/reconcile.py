"""Cron-сверка платежей: потерянные вебхуки и TON-цепочка.

Раз в 5 минут берём pending-платежи старше 2 минут:

- provider=ton: опрашиваем цепочку (TonPaymentVerifier) и выдаём Pro
  только на finalized transfer_notification; сам рейл включается
  флагом TON_ENABLE=1 (решение 2026-11-12, карточка t_83271a77),
  без флага платёж пропускается без действий;
- provider=crypto (Cryptomus): запрашиваем детали платежа;
  включён только при CRYPTOMUS_ENABLE=1 и ключах.

Так оплата не теряется, если вебхук не дошёл, а повторная доставка
не удваивает тариф (идемпотентность в PaymentService).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from calsnap.db.models import Payment
from calsnap.db.repository import Repository
from calsnap.payments import cryptomus
from calsnap.payments.service import PaymentService, default_service

# re-export для тестов (monkeypatch патчит reconcile.CryptomusRail)
CryptomusError = cryptomus.CryptomusError
CryptomusRail = cryptomus.CryptomusRail

logger = logging.getLogger(__name__)

RECONCILE_INTERVAL_SECONDS = 300
RECONCILE_AFTER_SECONDS = 120


def is_final_paid(payload: dict) -> bool:
    status = str(payload.get("status", "")).lower()
    return status in ("paid", "paid_over") and bool(payload.get("is_final", False))


@dataclass(frozen=True)
class ReconciliationReport:
    checked: int = 0
    paid: int = 0
    failed: int = 0
    pending: int = 0
    skipped: int = 0

    def as_dict(self) -> dict:
        return {"checked": self.checked, "paid": self.paid,
                "failed": self.failed, "pending": self.pending,
                "skipped": self.skipped}


def _event_from_details(payload: dict):
    from calsnap.payments.base import PaymentEvent, PaymentStatus

    return PaymentEvent(
        reference=str(payload.get("order_id", "")),
        status=PaymentStatus.PAID,
        rail="crypto",
        provider_charge_id=str(payload.get("txid") or ""),
        payload=payload,
    )


async def _reconcile_cryptomus(service: PaymentService, payment: Payment) -> str:
    rail = service.rails.get("crypto")
    if rail is None:
        return "skipped"

    try:
        response = rail.fetch_payment_details(payment.id)
    except CryptomusError as exc:
        logger.warning("reconcile failed for %s: %s", payment.id, exc)
        return "skipped"
    payload = (response or {}).get("result") or {}
    if is_final_paid(payload):
        outcome = await service.apply_event(_event_from_details(payload))
        return "paid" if outcome in ("paid", "duplicate") else outcome
    if str(payload.get("status", "")) in ("fail", "cancel", "wrong_amount"):
        payment.status = "failed"
        return "failed"
    return "skipped"


async def reconcile_once(factory: async_sessionmaker) -> dict:
    """Один проход сверки. Возвращает статистику.

    Сессия коммитится в конце: иначе выданые Pro и статусы потеряются
    при закрытии сессии (проверено тестом и в проде).
    """
    stats = ReconciliationReport()
    async with factory() as session:
        threshold = datetime.now(UTC) - timedelta(seconds=RECONCILE_AFTER_SECONDS)
        result = await session.execute(
            select(Payment).where(
                Payment.status == "pending",
                Payment.created_at < threshold,
            )
        )
        pending = list(result.scalars().all())
        service = default_service(Repository(session))
        for payment in pending:
            stats = replace(stats, checked=stats.checked + 1)
            if payment.provider == "ton":
                if "ton" not in service.rails:
                    # Флаг TON_ENABLE выключен (решение 2026-11-12):
                    # сверка не выполняет действий.
                    stats = replace(stats, skipped=stats.skipped + 1)
                    continue
                outcome = await service.verify_ton_payment(payment.id)
                if outcome in ("paid", "duplicate"):
                    stats = replace(stats, paid=stats.paid + 1)
                elif outcome in ("pending", "not_found"):
                    stats = replace(stats, pending=stats.pending + 1)
                elif outcome == "wrong_amount":
                    payment.status = "failed"
                    stats = replace(stats, failed=stats.failed + 1)
                else:
                    stats = replace(stats, skipped=stats.skipped + 1)
                continue
            outcome = await _reconcile_cryptomus(service, payment)
            if outcome == "paid":
                stats = replace(stats, paid=stats.paid + 1)
            elif outcome == "failed":
                stats = replace(stats, failed=stats.failed + 1)
            else:
                stats = replace(stats, skipped=stats.skipped + 1)
        await session.commit()
    return stats.as_dict()


async def purge_photos_once(factory: async_sessionmaker) -> int:
    """Снимает просроченные ссылки на фото. Возвращает их число.

    Фабрика отдаёт AsyncSession, а очистка живёт в Repository.
    """
    async with factory() as session:
        purged = await Repository(session).purge_expired_photos()
        await session.commit()
    if purged:
        logger.info("photo links purged: %s", purged)
    return purged


async def reconcile_loop(factory: async_sessionmaker) -> None:
    """Фоновый цикл: сверка платежей + очистка просроченных фото."""
    while True:
        try:
            await reconcile_once(factory)
            await purge_photos_once(factory)
        except Exception as exc:  # цикл не должен умирать
            logger.warning("reconcile loop error: %s", exc)
        await asyncio.sleep(RECONCILE_INTERVAL_SECONDS)
