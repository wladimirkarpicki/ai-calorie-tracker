"""Cron-задача: напоминания о записи приёма пищи.

Запускается раз в 15 минут: выбирает пользователей, у которых включены
напоминания и чей момент (hh:mm) попадает в окно 15 минут, и шлёт нудж,
только если за сегодня после 10:00 ничего не записано.
"""

from __future__ import annotations

import logging

from calsnap.core.reminders import (
    parse_hhmm,
    reminder_text,
    should_send,
)

logger = logging.getLogger(__name__)

CHECK_HOUR = 10          # после этого часа проверяем записи
SEND_WINDOW_MIN = 15


async def reminders_job(ctx) -> dict:
    """Один проход: кому отправить напоминания."""
    from datetime import datetime

    from calsnap.db.repository import Repository

    now = datetime.now()
    stats = {"sent": 0, "checked": 0}
    async with ctx["factory"]() as session:
        repo = Repository(session)
        users = await repo._all_users_with_reminders()
        for user in users:
            stats["checked"] += 1
            decision = should_send(
                now=now,
                reminder_at=parse_hhmm(user.reminder_time),
                enabled=user.reminders_enabled,
                logged_after_morning=await repo.logged_after(
                    user.id, CHECK_HOUR))
            if not decision.send:
                continue
            lang = user.lang
            try:
                left = max((user.norm_kcal or 2000) - 0, 0)
                await ctx["bot"].send_message(
                    user.id, reminder_text(lang, left))
                await repo.set_reminder_sent(user.id)
                await session.commit()
                stats["sent"] += 1
            except Exception as exc:
                logger.warning("reminder failed for %s: %s", user.id, exc)
    return stats
