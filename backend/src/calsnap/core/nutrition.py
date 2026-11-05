"""Расчёт калорийности и нутриентов: чистые функции без зависимостей.

Правила (документированы в docs/06 и docs/07):

- белки и углеводы: 4 ккал/г, жиры: 9 ккал/г;
- алкоголь считается ОТДЕЛЬНО: 7 ккал/г (не должен попадать в белки);
- результат всегда может быть диапазоном: kcal_min..kcal_max;
- округление до целых ккал, нутриенты до 1 г.
"""

from __future__ import annotations

from dataclasses import dataclass

KCAL_PER_G = {"protein": 4.0, "fat": 9.0, "carbs": 4.0, "alcohol": 7.0}


@dataclass(frozen=True)
class Macros:
    protein_g: float
    fat_g: float
    carbs_g: float
    alcohol_g: float = 0.0


@dataclass(frozen=True)
class Energy:
    kcal: float
    protein_kcal: float
    fat_kcal: float
    carbs_kcal: float
    alcohol_kcal: float


def energy_from_macros(m: Macros) -> Energy:
    """Калории как сумма макронутриентов плюс отдельный алкоголь."""
    p = m.protein_g * KCAL_PER_G["protein"]
    f = m.fat_g * KCAL_PER_G["fat"]
    c = m.carbs_g * KCAL_PER_G["carbs"]
    a = m.alcohol_g * KCAL_PER_G["alcohol"]
    return Energy(kcal=p + f + c + a, protein_kcal=p, fat_kcal=f, carbs_kcal=c, alcohol_kcal=a)


def scale_macros(m: Macros, factor: float) -> Macros:
    if factor <= 0:
        raise ValueError("factor must be positive")
    return Macros(
        protein_g=m.protein_g * factor,
        fat_g=m.fat_g * factor,
        carbs_g=m.carbs_g * factor,
        alcohol_g=m.alcohol_g * factor,
    )


def apply_range(total_kcal: float, range_pct: float) -> tuple[int, int]:
    """Диапазон оценки по проценту (10 означает плюс-минус 10%)."""
    if not 0 <= range_pct <= 50:
        raise ValueError("range_pct must be within 0..50")
    lo = total_kcal * (1 - range_pct / 100.0)
    hi = total_kcal * (1 + range_pct / 100.0)
    return int(round(lo)), int(round(hi))


def combo_kcal(items: list[tuple[float, float]]) -> float:
    """Сумма (граммы, ккал_за_100г) по позициям: используется справочником."""
    total = 0.0
    for grams, kcal_per_100g in items:
        total += grams * kcal_per_100g / 100.0
    return total
