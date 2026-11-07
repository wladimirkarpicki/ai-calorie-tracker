"""Недельные задачи диетолога: отчёт за период и измеримые цели.

Логика (не медицинская, нутриционная):

- считаем только полные дни (день закрыт, если есть записи);
- дни в цели: |факт - норма| <= 10% либо факт <= норма при похудении;
- белок: цель 1.6 г на кг веса (диапазон 1.6-2.2 для силовых);
- задачи ставятся измеримо: "5 дней из 7 в цели", "белок >= цели 5 дней".
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DayFact:
    day: str            # ISO date
    kcal: float
    protein_g: float
    is_full: bool       # день залогирован (хоть один приём)


@dataclass(frozen=True)
class WeeklyReport:
    days_total: int
    days_full: int
    avg_kcal: float
    days_in_goal: int
    avg_protein_g: float
    protein_goal_g: float
    best_streak: int
    codes: tuple[str, ...]     # коды сгенерированных задач


PROTEIN_PER_KG = 1.6
GOAL_BAND_PCT = 0.10           # ±10% от нормы считаем "в цели"
TASKS_PER_WEEK = 3


def protein_goal_for(weight_kg: float) -> float:
    return round(weight_kg * PROTEIN_PER_KG, 0)


def _avg(values: list[float]) -> float:
    clean = [v for v in values if v is not None]
    return sum(clean) / len(clean) if clean else 0.0


def analyze_week(days: list[DayFact], norm_kcal: float,
                 goal: str, weight_kg: float) -> WeeklyReport:
    full = [d for d in days if d.is_full]
    protein_goal = protein_goal_for(weight_kg or 70)
    in_goal = 0
    for d in full:
        if goal == "weight_loss":
            in_goal += 1 if d.kcal <= norm_kcal * (1 + GOAL_BAND_PCT) else 0
        elif goal == "mass":
            in_goal += 1 if d.kcal >= norm_kcal * (1 - GOAL_BAND_PCT) else 0
        else:
            in_goal += 1 if abs(d.kcal - norm_kcal) <= norm_kcal * GOAL_BAND_PCT else 0
    streak = _best_streak([d.is_full for d in days])
    codes = _task_codes(full=len(full), in_goal=in_goal, total=len(days),
                        avg_kcal=_avg([d.kcal for d in full]),
                        norm_kcal=norm_kcal,
                        avg_protein=_avg([d.protein_g for d in full]),
                        protein_goal=protein_goal)
    return WeeklyReport(
        days_total=len(days),
        days_full=len(full),
        avg_kcal=round(_avg([d.kcal for d in full]), 0),
        days_in_goal=in_goal,
        avg_protein_g=round(_avg([d.protein_g for d in full]), 1),
        protein_goal_g=protein_goal,
        best_streak=streak,
        codes=tuple(codes),
    )


def _best_streak(flags: list[bool]) -> int:
    best = run = 0
    for f in flags:
        run = run + 1 if f else 0
        best = max(best, run)
    return best


def _task_codes(full: int, in_goal: int, total: int, avg_kcal: float,
                norm_kcal: float, avg_protein: float,
                protein_goal: float) -> list[str]:
    tasks: list[str] = []
    if full < total * 0.6:
        tasks.append("task_log_more")
    if in_goal < min(5, max(1, full)):
        tasks.append("task_days_in_goal")
    if avg_protein < protein_goal * 0.85:
        tasks.append("task_protein")
    if not tasks:
        tasks.append("task_hold")
    return tasks[:TASKS_PER_WEEK]


TASK_TEXT = {
    "task_log_more": ("Записывай каждый приём: цель на неделю - минимум 5 "
                      "дней с записями.",
                      "Log every meal: aim for at least 5 logged days this "
                      "week."),
    "task_days_in_goal": ("Цель на неделю: 5 дней в пределах нормы.",
                          "Aim for 5 days within your norm this week."),
    "task_protein": ("Добавь белок: цель - не меньше {p} г в среднем за "
                     "день.",
                     "Add protein: aim for at least {p} g per day on "
                     "average."),
    "task_hold": ("Отличная неделя. Держи темп и держи записи.",
                  "Great week. Keep the pace and keep logging."),
}


def task_texts(code: str, protein_goal_g: float,
               lang: str = "ru") -> str:
    ru, en = TASK_TEXT[code]
    text = en if lang == "en" else ru
    return text.format(p=int(protein_goal_g))
