"""Напоминания о записи приёмов пищи (US-8).

Правило: пользователь выбирает одно время (по умолчанию 12:00) и
включачение. Раз в 15 минут worker проверяет, кому пора напомнить:
напоминание уходит только если за сегодня ещё нет записей после 10:00
(иначе человек уже логировал еду и напоминать бессмысленно).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time


@dataclass(frozen=True)
class ReminderDecision:
    send: bool
    reason: str


def parse_hhmm(value: str, default: time = time(12, 0)) -> time:
    """'12:30' -> time. Пустое или битое значение -> default."""
    try:
        parts = value.strip().split(":")
        return time(int(parts[0]), int(parts[1]))
    except (ValueError, IndexError, AttributeError):
        return default


def due_now(now: datetime, reminder_at: time,
            window_minutes: int = 15) -> bool:
    """Попадает ли текущий момент в окно напоминания."""
    start = reminder_at
    minutes = now.hour * 60 + now.minute
    start_min = start.hour * 60 + start.minute
    return start_min <= minutes < start_min + window_minutes


def should_send(now: datetime, reminder_at: time, enabled: bool,
                logged_after_morning: bool) -> ReminderDecision:
    """Решение: напоминать или нет.

    logged_after_morning: есть ли записи за сегодня после 10:00.
    """
    if not enabled:
        return ReminderDecision(False, "disabled")
    if logged_after_morning:
        return ReminderDecision(False, "already logged")
    if not due_now(now, reminder_at):
        return ReminderDecision(False, "not in window")
    return ReminderDecision(True, "due")


def reminder_text(lang: str, kcal_left: int) -> str:
    """Текст напоминания: нейтральный нудж, не морализаторство."""
    if lang == "en":
        return (f"Nothing logged since this morning. About {kcal_left} kcal "
                f"left today. Send a photo of your meal and I will count it.")
    return (f"С утра ничего не записано. До нормы осталось около "
            f"{kcal_left} ккал. Пришли фото приёма пищи, и я посчитаю.")
