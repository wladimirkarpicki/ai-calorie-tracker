"""Вес как обратная связь диетолога: тренд и корректировка нормы.

Логика (продуктовое решение, не медицинское):

- сравниваем скользящее среднее за последние 7 дней с средним за
  предыдущие 7 дней: дневной шум веса сглаживается;
- целевой темп: снижение 0,5-1% массы в неделю, набор 0,25-0,5%;
- отклонение больше 2 недель подряд -> корректировка нормы на
  10% в нужную сторону, не более двух корректировок подряд;
- всё это нутриционная рекомендация, не медпретензия (docs/09).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class WeightPoint:
    day: date
    kg: float


@dataclass(frozen=True)
class Trend:
    weekly_change_pct: float   # изменение скользящего среднего, %
    weekly_change_kg: float    # то же в кг
    weeks_off_target: int      # сколько недель подряд мимо цели
    direction: str             # "down" | "up" | "flat"


@dataclass(frozen=True)
class NormAdjustment:
    apply: bool
    factor: float              # 0.9 или 1.1
    reason_ru: str
    reason_en: str


TARGET_LOSS_WEEKLY_PCT = 0.75     # середина диапазона 0,5-1
TARGET_GAIN_WEEKLY_PCT = 0.35     # середина диапазона 0,25-0,5
TOLERANCE_PCT = 0.25              # допустимое отклонение без корректировки
MAX_CONSECUTIVE_ADJUSTMENTS = 2
CORRECTION_STEP = 0.10            # шаг корректировки нормы 10%


def _sorted(points: list[WeightPoint]) -> list[WeightPoint]:
    return sorted(points, key=lambda p: p.day)


def _mean(values: list[float]) -> float | None:
    clean = [v for v in values if v is not None]
    if not clean:
        return None
    return sum(clean) / len(clean)


def moving_average(points: list[WeightPoint], window_days: int = 7) -> float | None:
    """Средний вес за последние window_days дней."""
    if not points:
        return None
    threshold = max(p.day for p in points) - timedelta(days=window_days - 1)
    return _mean([p.kg for p in points if p.day >= threshold])


def detect_trend(points: list[WeightPoint], goal: str) -> Trend:
    """Тренд последней недели к предыдущей + сколько недель подряд мимо цели.

    Для счёта недель подряд используем три окна по 7 дней: (n-2,n-1],
    (n-1,n], плюс среднее за всё ранее. Недель подряд может быть 0, 1
    или 2 (дальше - оценка "2+", порог корректировки).
    """
    pts = _sorted(points)
    if len(pts) < 2:
        return Trend(0.0, 0.0, 0, "flat")
    last_day = pts[-1].day

    def window_mean(end_day, start_day):
        values = [p.kg for p in pts if start_day <= p.day < end_day]
        return _mean(values)

    recent = window_mean(last_day + timedelta(days=1), last_day - timedelta(days=6))
    prev = window_mean(last_day - timedelta(days=6),
                       last_day - timedelta(days=13))
    older = window_mean(last_day - timedelta(days=13),
                        last_day - timedelta(days=20))
    recent_mean = recent if recent is not None else pts[-1].kg
    prev_mean = prev if prev is not None else recent_mean
    older_mean = older if older is not None else prev_mean

    delta_kg = recent_mean - prev_mean
    base = prev_mean or 1.0
    delta_pct = delta_kg / base * 100.0
    if delta_pct < -TOLERANCE_PCT:
        direction = "down"
    elif delta_pct > TOLERANCE_PCT:
        direction = "up"
    else:
        direction = "flat"

    target_pct = -TARGET_LOSS_WEEKLY_PCT if goal == "weight_loss" else \
        (TARGET_GAIN_WEEKLY_PCT if goal == "mass" else 0.0)

    def is_off(change_pct: float) -> bool:
        if target_pct == 0.0:
            return abs(change_pct) > 1.0
        if goal == "weight_loss":
            return change_pct > target_pct + TOLERANCE_PCT
        return change_pct < target_pct - TOLERANCE_PCT

    def safe_pct(newer, older_value):
        if older_value is None or newer is None or older_value == 0:
            return 0.0
        return (newer - older_value) / older_value * 100.0

    change_recent = safe_pct(recent_mean, prev_mean)
    change_prev = safe_pct(prev_mean, older_mean)
    weeks = 0
    if is_off(change_recent):
        weeks = 2 if is_off(change_prev) else 1

    return Trend(round(delta_pct, 2), round(delta_kg, 2), weeks, direction)


def recommend_norm_adjustment(trend: Trend, goal: str,
                              adjustments_done: int) -> NormAdjustment:
    """Корректировка нормы, если тренд мимо цели 2 недели подряд."""
    if adjustments_done >= MAX_CONSECUTIVE_ADJUSTMENTS:
        return NormAdjustment(False, 1.0,
                              "Две корректировки подряд - стабилизируй рацион "
                              "и записывай вес ежедневно.",
                              "Two corrections in a row: stabilise the diet "
                              "and weigh in daily.")
    if trend.weeks_off_target < 2:
        return NormAdjustment(
            False, 1.0,
            f"Тренд {trend.weekly_change_pct:+.2f}% за неделю - "
            "в пределах допустимого, норму не меняю.",
            f"Weekly trend {trend.weekly_change_pct:+.2f}% - within range, "
            "norm unchanged.")
    if goal == "weight_loss" and trend.weekly_change_pct > -TARGET_LOSS_WEEKLY_PCT + TOLERANCE_PCT:
        return NormAdjustment(
            True, 1.0 - CORRECTION_STEP,
            f"Вес стоит {trend.weeks_off_target} нед. при дефиците. "
            "Снижаю норму на 10%.",
            f"Weight is stuck {trend.weeks_off_target} weeks in deficit. "
            "Reducing the norm by 10%.")
    if goal == "mass" and trend.weekly_change_pct < TARGET_GAIN_WEEKLY_PCT - TOLERANCE_PCT:
        return NormAdjustment(
            True, 1.0 + CORRECTION_STEP,
            f"Вес не растёт {trend.weeks_off_target} нед. "
            "Повышаю норму на 10%.",
            f"Weight is not growing {trend.weeks_off_target} weeks. "
            "Raising the norm by 10%.")
    return NormAdjustment(
        False, 1.0,
        "Цель по весу выполняется, корректировка не нужна.",
        "The weight goal is on track, no correction needed.")


def weight_advice(trend: Trend, points: list[WeightPoint],
                  goal: str) -> list[tuple[str, str, str]]:
    """Советы по весу: (code, text_ru, text_en)."""
    out: list[tuple[str, str, str]] = []
    if len(points) < 2:
        out.append(("weight_no_data",
                    "Записывай вес раз в 2-3 дня: по тренду я скорректирую "
                    "норму.",
                    "Log your weight every 2-3 days: I adjust the norm by "
                    "the trend."))
        return out
    if trend.direction == "down" and goal == "weight_loss":
        out.append(("weight_down_good",
                    f"Вес вниз: {trend.weekly_change_kg:+.2f} кг за неделю. "
                    "Хороший темп.",
                    f"Weight is down: {trend.weekly_change_kg:+.2f} kg this "
                    "week. Good pace."))
    if trend.direction == "up" and goal == "mass":
        out.append(("weight_up_good",
                    f"Вес вверх: {trend.weekly_change_kg:+.2f} кг за неделю.",
                    f"Weight is up: {trend.weekly_change_kg:+.2f} kg this "
                    "week."))
    if trend.weeks_off_target >= 2:
        out.append(("weight_stuck",
                    f"Тренд мимо цели {trend.weeks_off_target} нед. "
                    "Проверь записи питания за эти дни.",
                    f"Trend off-target for {trend.weeks_off_target} weeks. "
                    "Review your food logs."))
    if abs(trend.weekly_change_pct) > 2.0:
        out.append(("weight_fast",
                    "Быстрый сдвиг веса: возможно вода или пропуски в "
                    "дневнике. Ориентируйся на среднее за 7 дней.",
                    "Fast weight shift: likely water or missed logs. Use "
                    "the 7-day average."))
    return out
