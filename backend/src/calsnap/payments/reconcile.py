"""Cron-сверка платежей: поиск потерянных вебхуков.

Раз в 5 минут берём pending-платежи старше 2 минут, запрашиваем
детали у Cryptomus (GET payment/details) и синхронизируем статус.
Так оплата не теряется, если вебхук не дошёл.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from calsnap.db.models import Payment
from calsnap.db.repository import Repository
from calsnap.payments.cryptomus import CryptomusError, CryptomusRail, fetch_payment_details
from calsnap.payments.service import PaymentService
from calsnap.payments.stars import StarsRail

logger = logging.getLogger(__name__)

RECONCILE_INTERVAL_SECONDS = 300
RECONCILE_AFTER_SECONDS = 120


def is_final_paid(payload: dict) -> bool:
    status = str(payload.get("status", "")).lower()
    return status in ("paid", "paid_over") and bool(payload.get("is_final", False))


async def reconcile_once(factory: async_sessionmaker) -> dict:
    """Один проход сверки. Возвращает статистику."""
    stats = {"checked": 0, "paid": 0, "failed": 0, "skipped": 0}
    if not CryptomusRail().payment_api_key:
        return stats
    async with factory() as session:
        threshold = datetime.now(UTC) - timedelta(seconds=RECONCILE_AFTER_SECONDS)
        result = await session.execute(
            select(Payment).where(
                Payment.status == "pending",
                Payment.created_at < threshold,
            )
        )
        pending = list(result.scalars().all())
        rail = CryptomusRail()
        service = PaymentService(Repository(session),
                                 {"stars": StarsRail(), "crypto": rail})
        for payment in pending:
            stats["checked"] += 1
            try:
                response = fetch_payment_details(payment.id)
            except CryptomusError as exc:
                logger.warning("reconcile failed for %s: %s", payment.id, exc)
                stats["skipped"] += 1
                continue
            payload = (response or {}).get("result") or {}
            if is_final_paid(payload):
                outcome = await service.apply_event(_event_from_details(payload))
                if outcome in ("paid", "duplicate"):
                    stats["paid"] += 1
            elif str(payload.get("status", "")) in ("fail", "cancel", "wrong_amount"):
                payment.status = "failed"
                await session.flush()
                stats["failed"] += 1
            else:
                stats["skipped"] += 1
    return stats


def _event_from_details(payload: dict):
    from calsnap.payments.base import PaymentEvent, PaymentStatus

    return PaymentEvent(
        reference=str(payload.get("order_id", "")),
        status=PaymentStatus.PAID,
        rail="crypto",
        provider_charge_id=str(payload.get("txid") or ""),
        payload=payload,
    )


async def reconcile_loop(factory: async_sessionmaker) -> None:
    while True:
        try:
            stats = await reconcile_once(factory)
            if stats["checked"]:
                logger.info("payments reconcile: %s", stats)
        except Exception as exc:  # цикл не должен умирать
            logger.warning("reconcile loop error: %s", exc)
        await asyncio.sleep(RECONCILE_INTERVAL_SECONDS)
