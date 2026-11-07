"""Тест границ дня: локальные границы приводятся к UTC.

QA-фикс 07.11.2026: SQLite отбрасывает tz-оффсет, приеём в 01:00 по
Москве (22:00 UTC предыдущего дня) попадал не в свой день.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from calsnap.db.repository import Repository


def bounds_for(tz_name: str, day: date):
    repo = object.__new__(Repository)
    user = type("U", (), {"tz": tz_name})()
    return repo._local_bounds(user, day)


def test_moscow_day_bounds_in_utc():
    start, end = bounds_for("Europe/Moscow", date(2026, 11, 7))
    # 7 ноября 2026, Москва UTC+3 -> полночь = 21:00 UTC 6 ноября
    assert start == datetime(2026, 11, 6, 21, 0, tzinfo=UTC)
    assert end == start + timedelta(days=1)
    assert start.tzinfo is not None


def test_tokyo_day_bounds_in_utc():
    start, _ = bounds_for("Asia/Tokyo", date(2026, 11, 7))
    # Токио UTC+9 -> полночь = 15:00 UTC 6 ноября
    assert start == datetime(2026, 11, 6, 15, 0, tzinfo=UTC)


def test_day_start_matches_bounds():
    repo = object.__new__(Repository)
    user = type("U", (), {"tz": "Europe/Moscow"})()
    # _local_day_start должен совпадать с началом дня _today
    expected_start, _ = repo._local_bounds(user, repo._today(user))
    assert repo._local_day_start(user) == expected_start


def test_early_morning_meal_lands_in_local_day():
    """Приём в 01:30 по Москве относится к текущему локальному дню."""
    day = date(2026, 11, 7)
    start, end = bounds_for("Europe/Moscow", day)
    moment = datetime(2026, 11, 7, 1, 30, tzinfo=ZoneInfo("Europe/Moscow"))
    assert start <= moment.astimezone(UTC) < end
