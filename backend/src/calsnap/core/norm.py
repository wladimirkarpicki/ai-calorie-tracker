"""Расчёт нормы калорий (Миффлин-Сан Жеору) и цели. Без зависимостей."""

from __future__ import annotations

from dataclasses import dataclass

ACTIVITY = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "high": 1.725,
}

GOAL_FACTOR = {
    "weight_loss": 0.85,   # дефицит 15%
    "maintain": 1.0,
    "mass": 1.10,          # профицит 10%
}


@dataclass(frozen=True)
class Profile:
    sex: str              # male | female
    age: int
    height_cm: float
    weight_kg: float
    activity: str = "light"
    goal: str = "weight_loss"


def bmr_mifflin_st_jeor(p: Profile) -> float:
    base = 10 * p.weight_kg + 6.25 * p.height_cm - 5 * p.age
    return base + 5 if p.sex == "male" else base - 161


def daily_norm_kcal(p: Profile) -> int:
    if p.sex not in ("male", "female"):
        raise ValueError("sex must be male or female")
    if p.activity not in ACTIVITY:
        raise ValueError(f"activity must be one of {sorted(ACTIVITY)}")
    if p.goal not in GOAL_FACTOR:
        raise ValueError(f"goal must be one of {sorted(GOAL_FACTOR)}")
    if not 10 <= p.age <= 100:
        raise ValueError("age must be within 10..100")
    if not 80 <= p.height_cm <= 250:
        raise ValueError("height_cm must be within 80..250")
    if not 30 <= p.weight_kg <= 300:
        raise ValueError("weight_kg must be within 30..300")
    tdee = bmr_mifflin_st_jeor(p) * ACTIVITY[p.activity] * GOAL_FACTOR[p.goal]
    return int(round(tdee))
