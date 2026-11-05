"""Локализация RU и EN. Все тексты бота живут только здесь.

Правила (docs/05): без эмодзи, без длинных тире, короткие фразы,
факты без оценок.
"""

from __future__ import annotations

RU = {
    "cmd_start": "start",
    "onboarding_goal": (
        "Пришли фото еды, и я скажу, сколько в ней калорий и БЖУ.\n"
        "Спрошу три вещи, чтобы считать твою норму.\n\n"
        "Какая у тебя цель?"
    ),
    "onboarding_goal_loss": "Снизить вес",
    "onboarding_goal_keep": "Поддержать",
    "onboarding_goal_mass": "Набрать массу",
    "onboarding_params": (
        "Немного данных для расчёта нормы (Миффлин-Сан Жеору):\n"
        "пол, возраст, рост, вес, активность.\n"
        "Можно пропустить, тогда поставлю средние значения."
    ),
    "onboarding_fill": "Заполнить",
    "onboarding_skip": "Пропустить",
    "onboarding_done": (
        "Готово. Норма примерно {kcal} ккал в день.\n"
        "Бесплатно: {limit} распознаваний в день, дневник и базовая "
        "статистика.\n\n"
        "Про точность честно: я оцениваю калории по фото с погрешностью "
        "20-40%, как и все подобные сервисы. Проверяй порции и правь "
        "оценку, это улучшает точность."
    ),
    "disclaimer": "Не медицинский совет. Для диет и заболеваний консультируйся с врачом.",
    "menu": "Меню",
    "menu_today": "Сегодня",
    "menu_stats": "Статистика",
    "menu_advice": "Рекомендации",
    "menu_profile": "Профиль",
    "menu_tariff": "Тариф",
    "menu_help": "Помощь",
    "photo_progress": "Анализирую фото. Обычно 5-10 секунд.",
    "photo_not_food": (
        "Не похоже на еду. Пришли фото блюда или напиши текстом, что съел."
    ),
    "photo_blurry": (
        "Плохо видно блюдо. Пересними при дневном свете и добавь "
        "референс (ложку) для оценки порции."
    ),
    "photo_multi": (
        "Вижу несколько блюд. Показать по одному или сложить всё в один "
        "приём?"
    ),
    "photo_multi_one": "По одному",
    "photo_multi_all": "Всё вместе",
    "photo_unavailable": (
        "Сервис перегружен, повторяю автоматически. Если не выйдет, "
        "введи блюдо текстом."
    ),
    "meal_card": (
        "{dish}\n"
        "Оценка: {kcal_min}-{kcal_max} ккал (порция около {grams} г)\n"
        "Белки {protein} г | Жиры {fat} г | Углеводы {carbs} г"
    ),
    "meal_low_confidence": "\nУверенность: низкая. Проверь порцию.",
    "meal_reference_hint": (
        "\n\nЧтобы точнее: пришли фото с ложкой или рукой рядом с тарелкой."
    ),
    "meal_done": "Готово",
    "meal_edit": "Поправить",
    "meal_other": "Другое блюдо",
    "meal_add_photo": "Добавить фото",
    "edit_title": "Что поправить?",
    "edit_portion_minus": "Порция -25%",
    "edit_portion_plus": "Порция +25%",
    "edit_half": "Половина",
    "edit_no_oil": "Без масла",
    "edit_no_sauce": "Без соуса",
    "edit_no_cheese": "Без сыра",
    "edit_phrase": "Написать фразой",
    "day_summary": (
        "Записала. Сегодня:\n"
        "Съедено {eaten} из {norm} ккал ({pct}%)\n"
        "Белки {protein} г | Жиры {fat} г | Углеводы {carbs} г\n"
        "Осталось {left} ккал."
    ),
    "limit_reached": (
        "Дневной лимит бесплатных распознаваний исчерпан ({limit} в день).\n"
        "Pro: без дневного лимита, период-статистика и рекомендации.\n"
        "199 ₽/мес или 1 490 ₽/год. Отмена в один тап."
    ),
    "pro_month": "Pro за 199 ₽",
    "pro_year": "Pro за 1 490 ₽",
    "not_now": "Не сейчас",
    "paywall_price_before": (
        "Цена до оплаты: 199 ₽/мес или 1 490 ₽/год. Триала с молчаливым "
        "списанием нет. Поддержка и возвраты: /paysupport."
    ),
    "privacy_note": (
        "Фото удаляются через 24 часа. Полное удаление аккаунта и "
        "данных: /delete_me. Политика: /privacy. Не медицинский совет."
    ),
}

EN = {
    "cmd_start": "start",
    "onboarding_goal": (
        "Send a photo of your food and I will tell you its calories "
        "and macros.\n"
        "I will ask three things to compute your daily norm.\n\n"
        "What is your goal?"
    ),
    "onboarding_goal_loss": "Lose weight",
    "onboarding_goal_keep": "Maintain",
    "onboarding_goal_mass": "Gain mass",
    "onboarding_params": (
        "A few data points for the norm (Mifflin-St Jeor): sex, age, "
        "height, weight, activity.\n"
        "You can skip, then I use average values."
    ),
    "onboarding_fill": "Fill in",
    "onboarding_skip": "Skip",
    "onboarding_done": (
        "Done. Your norm is about {kcal} kcal per day.\n"
        "Free: {limit} recognitions per day, diary and basic statistics."
    ),
    "disclaimer": "Not medical advice. Consult a doctor for diets and conditions.",
    "menu": "Menu",
    "menu_today": "Today",
    "menu_stats": "Statistics",
    "menu_advice": "Advice",
    "menu_profile": "Profile",
    "menu_tariff": "Tariff",
    "menu_help": "Help",
    "photo_progress": "Analyzing the photo. Usually 5-10 seconds.",
    "photo_not_food": (
        "This does not look like food. Send a photo of a dish or type "
        "what you ate."
    ),
    "photo_blurry": (
        "The dish is not visible well. Retake in daylight and add a "
        "reference (spoon) for the portion estimate."
    ),
    "photo_multi": (
        "I see several dishes. Show them one by one or sum them into "
        "one meal?"
    ),
    "photo_multi_one": "One by one",
    "photo_multi_all": "All together",
    "photo_unavailable": (
        "The service is overloaded, retrying automatically. If it fails, "
        "type the dish as text."
    ),
    "meal_card": (
        "{dish}\n"
        "Estimate: {kcal_min}-{kcal_max} kcal (portion about {grams} g)\n"
        "Protein {protein} g | Fat {fat} g | Carbs {carbs} g"
    ),
    "meal_low_confidence": "\nConfidence: low. Check the portion.",
    "meal_reference_hint": (
        "\n\nFor better accuracy: send a photo with a spoon or your hand "
        "next to the plate."
    ),
    "meal_done": "Done",
    "meal_edit": "Correct",
    "meal_other": "Other dish",
    "meal_add_photo": "Add photo",
    "edit_title": "What to correct?",
    "edit_portion_minus": "Portion -25%",
    "edit_portion_plus": "Portion +25%",
    "edit_half": "Half",
    "edit_no_oil": "No oil",
    "edit_no_sauce": "No sauce",
    "edit_no_cheese": "No cheese",
    "edit_phrase": "Write a phrase",
    "day_summary": (
        "Saved. Today:\n"
        "Eaten {eaten} of {norm} kcal ({pct}%)\n"
        "Protein {protein} g | Fat {fat} g | Carbs {carbs} g\n"
        "Left {left} kcal."
    ),
    "limit_reached": (
        "Daily free recognition limit reached ({limit} per day).\n"
        "Pro: no daily limit, period statistics and advice.\n"
        "$2.99/month or $19.99/year. Cancel in one tap."
    ),
    "pro_month": "Pro for $2.99",
    "pro_year": "Pro for $19.99",
    "not_now": "Not now",
    "paywall_price_before": (
        "Price before payment: $2.99/month or $19.99/year. No trial with "
        "silent charge. Support and refunds: /paysupport."
    ),
    "privacy_note": (
        "Photos are deleted after 24 hours. Full account and data "
        "deletion: /delete_me. Policy: /privacy. Not medical advice."
    ),
}

SUPPORTED = ("ru", "en")


def normalize(lang: str | None) -> str:
    if lang and lang.lower().startswith("en"):
        return "en"
    return "ru"


def t(lang: str | None, key: str) -> str:
    catalog = EN if normalize(lang) == "en" else RU
    return catalog[key]


def fmt(lang: str | None, key: str, **kwargs) -> str:
    return t(lang, key).format(**kwargs)
