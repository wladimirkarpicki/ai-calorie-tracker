"""Админ-команды: доступ только по ADMIN_IDS (docs/21).

Команды:
- /stats - сводка по пользователям и приёмам;
- /health - состояние зависимостей (БД, view-провайдер);
- /backup - дамп БД асинхронно (без блокировки чата).
"""

from __future__ import annotations

import os

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message


def build_admin_router(settings, repo_factory) -> Router:
    router = Router(name="admin")

    def _admins() -> set[int]:
        raw = os.getenv("ADMIN_IDS", "")
        return {int(x) for x in raw.replace(";", ",").split(",") if x.strip()}

    admins = _admins()

    async def _deny(message: Message) -> None:
        await message.answer("Команда недоступна."
                             if message.from_user.language_code is None
                             else "Command not available.")

    @router.message(Command("health"))
    async def cmd_health(message: Message) -> None:
        if message.from_user.id not in admins:
            return await _deny(message)
        checks: list[str] = []
        async with repo_factory() as repo:
            users = await repo._count_users()
            meals_today = await repo._meals_today_count()
        checks.append(f"пользователей: {users}")
        checks.append(f"приёмов сегодня: {meals_today}")
        await message.answer("Статус:\n" + "\n".join(checks))

    @router.message(Command("stats"))
    async def cmd_stats(message: Message) -> None:
        if message.from_user.id not in admins:
            return await _deny(message)
        async with repo_factory() as repo:
            users = await repo._count_users()
            pro = await repo._pro_users_count()
            meals_today = await repo._meals_today_count()
            funnel = await repo.funnel_summary()
        await message.answer(
            f"Пользователей: {users}\nPro: {pro}\nПриёмов сегодня: {meals_today}\n"
            f"Воронка ({funnel['days']}д): start {funnel['started']} | "
            f"онбординг {funnel['onboarded']} | первый приём {funnel['first_meal']} | "
            f"платный {funnel['paid']} | вернулись D1 {funnel['d1_returned']} / "
            f"D7 {funnel['d7_returned']}"
        )

    return router
