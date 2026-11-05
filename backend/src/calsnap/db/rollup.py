"""Дневной итог: агрегация приёмов и сводка. Логика без SQL."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class MealRow:
    kcal: Decimal
    protein_g: Decimal
    fat_g: Decimal
    carbs_g: Decimal
    alcohol_g: Decimal


@dataclass(frozen=True)
class DaySummary:
    eaten_kcal: Decimal
    protein_g: Decimal
    fat_g: Decimal
    carbs_g: Decimal
    alcohol_g: Decimal


@dataclass(frozen=True)
class DayProgress:
    norm_kcal: int
    summary: DaySummary

    @property
    def eaten(self) -> int:
        return int(round(float(self.summary.eaten_kcal)))

    @property
    def left(self) -> int:
        return self.norm_kcal - self.eaten

    @property
    def pct(self) -> int:
        if self.norm_kcal <= 0:
            return 0
        return int(round(self.eaten * 100 / self.norm_kcal))


def summarize(meals: list[MealRow]) -> DaySummary:
    total = DaySummary(Decimal(0), Decimal(0), Decimal(0), Decimal(0), Decimal(0))
    for m in meals:
        total = DaySummary(
            eaten_kcal=total.eaten_kcal + m.kcal,
            protein_g=total.protein_g + m.protein_g,
            fat_g=total.fat_g + m.fat_g,
            carbs_g=total.carbs_g + m.carbs_g,
            alcohol_g=total.alcohol_g + m.alcohol_g,
        )
    return total


def progress(norm_kcal: int, meals: list[MealRow]) -> DayProgress:
    return DayProgress(norm_kcal=norm_kcal, summary=summarize(meals))
