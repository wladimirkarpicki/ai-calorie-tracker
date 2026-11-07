"""Команды веса: /weight 82.5 и тренд в рекомендациях.

Дсетолог коррекирует норму по факту веса, а не по обещаниям.
"""

from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message


def build_weight_router(repo_factory) -> Router:
    router = Router(name="weights")

    @router.message(Command("weight"))
    async def cmd_weight(message: Message) -> None:
        async with repo_factory() as repo:
            lang = repo.lang_of(message.from_user.id)
        parts = (message.text or "").replace(",", ".").split()
        if len(parts) < 2:
            await message.answer(
                "Напиши вес одной строкой: /weight 82.5"
                if lang == "ru" else
                "Write your weight in one line: /weight 82.5")
            return
        try:
            kg = float(parts[1])
        except ValueError:
            await message.answer(
                "Не разобрал вес. Пример: /weight 82.5"
                if lang == "ru" else
                "Could not parse the weight. Example: /weight 82.5")
            return
        if not (30 <= kg <= 300):
            await message.answer(
                "Вес должен быть в диапазоне 30-300 кг."
                if lang == "ru" else "Weight must be between 30 and 300 kg.")
            return
        async with repo_factory() as repo:
            await repo.add_weight(message.from_user.id, kg)
            payload = await repo.weight_trend_payload(message.from_user.id,
                                                     lang)
            await repo.session.commit()
        trend = payload["trend"]
        adj = payload["adjustment"]
        lines = [
            f"Записал вес: {kg:.1f} кг." if lang == "ru"
            else f"Weight logged: {kg:.1f} kg.",
            f"Тренд: {trend['weekly_change_pct']:+.2f}% за неделю "
            f"({trend['weekly_change_kg']:+.2f} кг)"
            if lang == "ru" else
            f"Trend: {trend['weekly_change_pct']:+.2f}% this week "
            f"({trend['weekly_change_kg']:+.2f} kg)",
            adj["reason"],
        ]
        await message.answer("\n".join(str(line) for line in lines))

    @router.message(Command("trend"))
    async def cmd_trend(message: Message) -> None:
        async with repo_factory() as repo:
            lang = repo.lang_of(message.from_user.id)
            payload = await repo.weight_trend_payload(message.from_user.id,
                                                     lang)
        trend = payload["trend"]
        if payload["points"] < 2:
            await message.answer(payload["advice"][0]["text"]
                                 if payload["advice"] else "")
            return
        await message.answer(
            f"Замеров: {payload['points']}, последний: "
            f"{payload['last_kg']:.1f} кг\n"
            f"Тренд: {trend['weekly_change_pct']:+.2f}% за неделю, "
            f"недель мимо цели: {trend['weeks_off_target']}\n"
            f"{payload['adjustment']['reason']}"
            if lang == "ru" else
            f"Measurements: {payload['points']}, last: "
            f"{payload['last_kg']:.1f} kg\n"
            f"Trend: {trend['weekly_change_pct']:+.2f}% this week, "
            f"weeks off target: {trend['weeks_off_target']}\n"
            f"{payload['adjustment']['reason']}")

    @router.message(Command("week"))
    async def cmd_week(message: Message) -> None:
        """Недельный отчёт и задачи от диетолога."""
        async with repo_factory() as repo:
            lang = repo.lang_of(message.from_user.id)
            payload = await repo.weekly_payload(message.from_user.id, lang)
        lines = [
            "Неделя: средние {a} ккал/день при норме {n}".format(
                a=int(payload["avg_kcal"]), n=payload["norm_kcal"])
            if lang == "ru" else
            "Week: {a} kcal/day average vs norm {n}".format(
                a=int(payload["avg_kcal"]), n=payload["norm_kcal"]),
            "Дней с записями: {d}/{t}, дней в цели: {g}, лучшая серия: "
            "{s}".format(d=payload["days_full"], t=payload["days_total"],
                        g=payload["days_in_goal"], s=payload["best_streak"])
            if lang == "ru" else
            "Logged days: {d}/{t}, in goal: {g}, best streak: "
            "{s}".format(d=payload["days_full"], t=payload["days_total"],
                        g=payload["days_in_goal"], s=payload["best_streak"]),
            "Белок в среднем: {p} г (цель {q} г)".format(
                p=int(payload["avg_protein_g"]), q=int(payload["protein_goal_g"]))
            if lang == "ru" else
            "Average protein: {p} g (goal {q} g)".format(
                p=int(payload["avg_protein_g"]), q=int(payload["protein_goal_g"])),
        ]
        if payload["tasks"]:
            lines.append("Задачи на неделю:" if lang == "ru"
                         else "Goals for the week:")
            for task in payload["tasks"]:
                lines.append(f"- {task['text']}")
        lines.append(payload["disclaimer"])
        await message.answer("\n".join(lines))

    return router
