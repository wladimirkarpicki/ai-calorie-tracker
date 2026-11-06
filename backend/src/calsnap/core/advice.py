"""Дневные рекомендации: правила без медпретензий (US-16).

Совет считается от дневных итогов и нормы: сколько осталось ккал,
какие макросы отстают, вода, серия дней. Формулировки нейтральные,
без оценок и без медицинских назначений (docs/05, docs/09).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DayInput:
    norm_kcal: int
    eaten_kcal: int
    protein_g: float
    fat_g: float
    carbs_g: float
    alcohol_g: float = 0.0


@dataclass(frozen=True)
class Advice:
    code: str
    text_ru: str
    text_en: str


# Цели по макросам от нормы (доли и ккал/г): белки 30%, жиры 30%, углеводы 40%
MACRO_SPLIT = {"protein": 0.30, "fat": 0.30, "carbs": 0.40}
KCAL_PER_G = {"protein": 4.0, "fat": 9.0, "carbs": 4.0}


def _targets(norm_kcal: int) -> dict[str, float]:
    return {
        key: norm_kcal * share / KCAL_PER_G[key]
        for key, share in MACRO_SPLIT.items()
    }


def daily_advice(day: DayInput, lang: str = "ru") -> list[Advice]:
    """Возвращает 0-3 совета, отсортированных по важности."""
    advice: list[Advice] = []
    left = day.norm_kcal - day.eaten_kcal
    targets = _targets(day.norm_kcal)

    def pick(code: str, ru: str, en: str) -> None:
        advice.append(Advice(code=code, text_ru=ru, text_en=en))

    if day.eaten_kcal <= 0:
        pick("empty_day",
             "Съедено 0 ккал. Начни с фото завтрака, и я посчитаю итог.",
             "Nothing logged yet. Start with a breakfast photo.")
    if day.eaten_kcal > day.norm_kcal * 1.1 and day.eaten_kcal > 0:
        over = day.eaten_kcal - day.norm_kcal
        pick("over_norm",
             f"Выше нормы на {over:.0f} ккал. Это один день, не приговор: "
             "вернись к ритму на следующем.",
             f"{over:.0f} kcal above the norm. One day does not break "
             "the pattern.")
    if day.protein_g < targets["protein"] * 0.6 and left > 200:
        pick("low_protein",
             "Белка мало. Добавь яйцо, творог, курицу или рыбу до ужина.",
             "Protein is low. Add eggs, cottage cheese, chicken or fish "
             "before dinner.")
    if day.fat_g < targets["fat"] * 0.6 and left > 200:
        pick("low_fat",
             "Жиров мало. Орехи, оливковое масло или авокадо закрывают "
             "норму.",
             "Fat is low. Nuts, olive oil or avocado close the gap.")
    if day.carbs_g > targets["carbs"] * 1.5:
        pick("high_carbs",
             "Углеводов много. Овощи и клетчатка сделают день ровнее.",
             "Carbs are high. Vegetables and fibre even out the day.")
    if day.alcohol_g > 0:
        pick("alcohol_noted",
             "Алкоголь учтён отдельно (7 ккал/г) и влияет на итог дня.",
             "Alcohol is counted separately (7 kcal per g) and counts "
             "toward the day.")
    if 0 < left < 150:
        pick("near_norm",
             f"Осталось {left:.0f} ккал: лёгкий ужин закрывает день.",
             f"{left:.0f} kcal left: a light supper closes the day.")

    if lang != "ru":
        return [Advice(code=a.code, text_ru=a.text_ru, text_en=a.text_en)
                for a in advice[:3]]
    return advice[:3]


def advice_texts(day: DayInput, lang: str = "ru") -> list[str]:
    return [a.text_en if lang == "en" else a.text_ru
            for a in daily_advice(day, lang)]
