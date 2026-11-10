"""Экспорт персональных данных пользователя (152-ФЗ, ст. 20).

Субъект персональных данных вправе получить информацию о своих данных
и получить их в машиночитаемом виде. Реализация:

- CSV-дневник: одна строка на ингредиент приёма (плоская таблица для
  открытия в Excel/Google Sheets);
- JSON-архив: профиль, приёмы с составом, взвешивания, события воронки.

Модуль намеренно чистый: принимает уже подготовленные записи (ORM-объекты
или dataclass) и возвращает текст/структуры, поэтому тестируется без БД
и без aiogram.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

# Порядок колонок фиксирован: он же схема CSV-экспорта.
CSV_COLUMNS = (
    "day",
    "time",
    "eaten_at_utc",
    "meal_id",
    "meal_type",
    "source",
    "status",
    "dish",
    "grams",
    "kcal_min",
    "kcal_max",
    "kcal_mid",
    "protein_g",
    "fat_g",
    "carbs_g",
    "alcohol_g",
    "confidence",
    "model",
    "photo_retained",
)


@dataclass(frozen=True)
class ExportItem:
    """Строка ингредиента приёма в плоском экспорте."""

    day: str                      # локальная дата пользователя, ISO
    time: str                     # локальное время, HH:MM
    eaten_at_utc: str             # UTC-инстант в ISO
    meal_id: int
    meal_type: str
    source: str
    status: str
    dish: str
    grams: float
    kcal_min: int | None
    kcal_max: int | None
    protein_g: float | None
    fat_g: float | None
    carbs_g: float | None
    alcohol_g: float | None
    confidence: float | None
    model: str | None
    photo_retained: bool


def _num(value: Any) -> str:
    """Число в CSV: пустая строка вместо None, без экспоненты.

    format(...,'f') плюс подсрез нулей даёт "180" для 180.0 и "0.85"
    для 0.85: точность не теряется, а экспоненты (которую Excel
    воспринимает как текст) не появляются.
    """
    if value is None:
        return ""
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return ""
        text = format(value, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"
    return str(value)


def _int(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        value = int(value)
    return str(int(value))


def _bool_text(value: bool) -> str:
    return "yes" if value else "no"


def _mid(kcal_min: Any, kcal_max: Any) -> Any:
    if kcal_min is None or kcal_max is None:
        return None
    return (float(kcal_min) + float(kcal_max)) / 2


def item_row(item: ExportItem) -> list[str]:
    """Плоская строка CSV для одного ингредиента приёма."""
    return [
        item.day,
        item.time,
        item.eaten_at_utc,
        _int(item.meal_id),
        item.meal_type,
        item.source,
        item.status,
        item.dish,
        _num(item.grams),
        _int(item.kcal_min),
        _int(item.kcal_max),
        _num(_mid(item.kcal_min, item.kcal_max)),
        _num(item.protein_g),
        _num(item.fat_g),
        _num(item.carbs_g),
        _num(item.alcohol_g),
        _num(item.confidence),
        item.model or "",
        _bool_text(item.photo_retained),
    ]


def build_meals_csv(items: Iterable[ExportItem]) -> str:
    """CSV-дневник: заголовок фиксирован, перенос строки LF.

    Пустой дневник даёт только заголовок: файл всегда валиден, поэтому
    команда /export не нуждается в отдельной ветке "данных нет".
    """
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(CSV_COLUMNS)
    for item in items:
        writer.writerow(item_row(item))
    return out.getvalue()


def build_weights_csv(rows: Iterable[dict]) -> str:
    """CSV взвешиваний: day, kg, measured_at_utc, source."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(("day", "kg", "measured_at_utc", "source"))
    for row in rows:
        writer.writerow([
            row.get("day", ""),
            _num(row.get("kg")),
            row.get("measured_at_utc", ""),
            row.get("source", ""),
        ])
    return out.getvalue()


def build_export_json(payload: dict) -> str:
    """JSON-архив данных пользователя (для Mini App и для выгрузки).

    payload уже собран репозиторием; здесь только сериализация с
    отсортированными ключами и читаемым отступом (сохраняется как файл).
    """
    prepared = _jsonable(payload)
    return json.dumps(prepared, ensure_ascii=False, indent=2,
                      sort_keys=True, default=str)


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        # naive-время считаем UTC: репозиторий и так отдаёт aware-stamp,
        # но правило фиксируем явно, чтобы локальная таймона машины
        # не подменяла собой серверную.
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).isoformat()
    return value


def export_filename(fmt: str = "csv", stamp: datetime | None = None) -> str:
    """Имя файла выгрузки: calsnap-export-YYYYMMDD-HHMMSS.<fmt>."""
    stamp = stamp or datetime.now(UTC)
    ext = "csv" if fmt == "csv" else "json"
    return f"calsnap-export-{stamp:%Y%m%d-%H%M%S}.{ext}"


def export_summary(payload: dict) -> dict:
    """Цифры для подписи к файлу: приёмы, ингредиенты, взвешивания."""
    meals = payload.get("meals") or []
    items = payload.get("items") or []
    weights = payload.get("weights") or []
    return {
        "meals": len(meals),
        "items": len(items),
        "weights": len(weights),
    }
