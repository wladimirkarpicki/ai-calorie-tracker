"""Топ-блюд периода (диетолог: «что вы едите чаще всего»).

Чистый слой: на входе уже подготовленные строки приёмов (блюдо,
граммы, ккал этого ингредиента), на выходе — упорядоченный топ с
долей калоража периода. Медицинских советов не даёт: только факты
дневника, поэтому тестируется без БД и без сетей.
"""

from __future__ import annotations

from typing import Any

TOP_LIMIT = 5


def _norm_name(raw: Any) -> str:
    return " ".join(str(raw or "").split())


def _key(raw: str) -> str:
    return _norm_name(raw).lower()


def _grams(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _kcal(value: Any) -> float:
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0


def top_dishes(items: list[dict], limit: int = TOP_LIMIT) -> list[dict]:
    """Топ блюд: чаще всего → больше калоража, с долей от периода.

    Каждая строка items — одно блюдо в одном приёме («раз» = один
    ингредиент/блюдо дневника). Доля share_pct считается от суммы
    ккал всех переданных строк: отрицательные и нулевые значения в
    знаменатель не идут, деление на ноль даёт 0.
    """
    if limit <= 0:
        return []
    acc: dict[str, dict] = {}
    total = 0.0
    for row in items:
        dish = _norm_name(row.get("dish"))
        if not dish:
            continue
        grams = _grams(row.get("grams"))
        kcal = _kcal(row.get("kcal"))
        key = _key(dish)
        bucket = acc.get(key)
        if bucket is None:
            acc[key] = {"dish": dish, "times": 1, "grams": grams,
                        "kcal": kcal}
        else:
            bucket["times"] += 1
            bucket["grams"] += grams
            bucket["kcal"] += kcal
        total += kcal
    rows = sorted(acc.values(),
                  key=lambda r: (-r["times"], -r["kcal"], r["dish"]))
    for row in rows:
        row["grams"] = round(row["grams"], 1)
        row["kcal"] = round(row["kcal"], 0)
        row["share_pct"] = int(round(row["kcal"] / total * 100)) if total > 0 \
            else 0
    return rows[:limit]
