"""Политика лимитов распознаваний (docs/04, docs/03).

Free: 5 распознаваний в день.
Pro: fair-use 60 в день (без дневного лимита по правилам, но с защитой
от абуза).
"""

from __future__ import annotations

from dataclasses import dataclass

FREE_DAILY_LIMIT = 5
PRO_FAIR_USE_DAILY = 60


@dataclass(frozen=True)
class Quota:
    used_today: int
    tariff: str  # free | pro_month | pro_year


def remaining(q: Quota) -> int | float:
    if q.tariff.startswith("pro"):
        return max(PRO_FAIR_USE_DAILY - q.used_today, 0)
    return max(FREE_DAILY_LIMIT - q.used_today, 0)


def is_exhausted(q: Quota) -> bool:
    return remaining(q) <= 0
