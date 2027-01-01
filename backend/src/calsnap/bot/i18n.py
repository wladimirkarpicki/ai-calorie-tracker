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
    "menu_week": "Неделя",
    "menu_weight": "Вес",
    "menu_advice": "Рекомендации",
    "menu_profile": "Профиль",
    "menu_tariff": "Тариф",
    "menu_export": "Экспорт",
    "menu_repeat": "Повтор",
    "menu_help": "Помощь",
    "photo_progress": "Анализирую фото. Обычно 5-10 секунд.",
    "photo_not_food": (
        "Не похоже на еду. Пришли фото блюда или напиши текстом, что съел."
    ),
    "weight_parse_error": "Не разобрал вес. Пример: /weight 82.5",
    "weight_logged": "Записал вес: {kg:.1f} кг.",
    "reminders_help": (
        "Напоминания: напомню, если с утра ничего не записано.\n\n"
        "/reminders on - включить (по умолчанию 12:00)\n"
        "/reminders 13:30 - сменить время\n"
        "/reminders off - выключить"
    ),
    "reminders_on": "Напоминания включены.",
    "reminders_off": "Напоминания выключены.",
    "reminders_set": "Буду напоминать в {time}.",
    "reminders_time_error": "Не понял время. Пример: /reminders 13:30",
    "export_caption": (
        "Ваши данные: {meals} приёмов, {weights} взвешиваний. "
        "CSV открывается в Excel, JSON-версия есть в Mini App. "
        "Полное удаление: /delete_me."
    ),
    "repeat_choose": (
        "Что повторить? Выбери приём из истории: калории и состав "
        "перенесутся в сегодня, без фото и распознавания."
    ),
    "repeat_empty": (
        "Пока нечего повторять: сначала добавь приём пищи."
    ),
    "repeat_not_found": (
        "Приём не найден. Открой /repeat ещё раз."
    ),
    "barcode_not_found": (
        "Продукт не найден по штрихкоду. Пришли фото или напиши название "
        "и вес."
    ),
    "meal_saved": "Записал: {name}, {kcal:.0f} ккал. Дневник обновлён.",
    "text_parse_error": (
        "Не разобрал текст. Опиши блюда проще или пришли фото."
    ),
    "meal_saved_diary": "Записал в дневник.",
    "save_grams": "Записать {g:.0f} г",
    "text_meal_card": (
        "{dish}\n"
        "Оценка: {kcal_min}-{kcal_max} ккал "
        "(по описанию, порция около {grams:.0f} г)"
    ),
    "text_edit_hint": (
        "Напиши уточнение, например: 'плов 250 г, салат 150 г'."
    ),
    "product_card": (
        "{name}\n"
        "Бренд: {brand}\n"
        "{kcal:.0f} ккал на {grams:.0f} г "
        "(на 100 г: {kcal_100g:.0f} ккал)\n"
        "Белки {protein:.1f} г | Жиры {fat:.1f} г | "
        "Углеводы {carbs:.1f} г\n"
        "Источник: {source}"
    ),
    "product_unnamed": "продукт",
    "product_gone": "Продукт не найден",
    "payment_done": "Pro активирован. Спасибо!",
    "payment_unknown": (
        "Платёж получен, но не распознан. Напиши в поддержку /paysupport."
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
        "Сегодня:\n"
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
    "not_now_done": "Хорошо, остаёмся на бесплатном тарифе.",
    "day_saved": "Записал.\n",
    "stats_summary": (
        "За {days} дней:\n"
        "В среднем {avg} ккал за день с записями, норма {norm}\n"
        "Дней с записями: {logged}, в цели: {in_goal}\n"
        "Лучшая серия, дней: {streak}"
    ),
    "stats_top": "Больше всего калорий:",
    "stats_top_row": "- {dish}: {kcal} ккал",
    "stats_empty": "За {days} дней записей нет. Пришли фото еды.",
    "profile_card": (
        "Цель: {goal}\n"
        "Активность: {activity}\n"
        "Вес: {weight}\n"
        "Норма: {norm} ккал в день\n"
        "Тариф: {tariff}\n\n"
        "Изменить данные: /start"
    ),
    "profile_weight": "{kg:.1f} кг",
    "profile_weight_unknown": "не указан",
    "paywall_price_before": (
        "Цена до оплаты: 199 ₽/мес или 1 490 ₽/год. Триала с молчаливым "
        "списанием нет. Поддержка и возвраты: /paysupport."
    ),
    "privacy_note": (
        "Фото не хранятся: ссылка удаляется сразу после анализа. "
        "Полное удаление аккаунта и данных: /delete_me. "
        "Политика: /privacy. Не медицинский совет."
    ),
    "privacy_not_published": (
        "Полная политика обработки данных готовится: оператор и реквизиты "
        "заполняются и утверждаются заказчиком (черновик: docs/27).\n\n"
        "Коротко: фото не хранятся, аккаунт и данные удаляются командой "
        "/delete_me, бот не даёт медицинских советов."
    ),
    "privacy_full": (
        "Политика CalSnap в отношении обработки персональных данных\n\n"
        "1. Оператор: {operator}. Контакт для обращений: {contact}.\n"
        "2. Какие данные обрабатываются: идентификатор Telegram, имя и "
        "язык интерфейса; фотографии блюд, текстовые описания еды, "
        "голосовые сообщения; параметры профиля (пол, год рождения, рост, "
        "вес, уровень активности, цель); записи дневника питания и истории "
        "веса; факт и реквизиты платежей (провайдер Telegram Stars).\n"
        "3. Цели обработки: распознавание блюд и подсчёт калорий и БЖУ, "
        "ведение дневника питания, рекомендации и напоминания, проверка "
        "дневного лимита, проведение платежей.\n"
        "4. Правовое основание: согласие пользователя, данное при старте "
        "бота (кнопка «Согласен»).\n"
        "5. Фото не хранятся: ссылка на фото удаляется сразу после "
        "анализа. Текст и голос используются только для разбора приёма "
        "пищи.\n"
        "6. Где хранятся данные: на сервере оператора ({location}), в "
        "базе PostgreSQL, в зашифрованном соединении (TLS) передаются.\n"
        "7. Кому передаются: Telegram (доставка сообщений бота), "
        "провайдеры распознавания ({providers}), провайдер оплаты "
        "Telegram Stars. Трансграничная передача: {transborder}.\n"
        "8. Сколько хранится: до удаления аккаунта. Команда /delete_me "
        "удаляет дневник, вес и профиль сразу; учётные записи об оплате "
        "сохраняются на срок, требуемый законом.\n"
        "9. Права пользователя: получить выгрузку данных, исправить, "
        "удалить, отозвать согласие командами бота (/delete_me) или "
        "обращением к оператору ({contact}).\n"
        "10. CalSnap не медицинский сервис: все рекомендации "
        "нутриционные, а не медицинские. Консультация врача требуется при "
        "диетах и заболеваниях.\n"
        "11. Изменения политики публикуются в боте и вступают в силу с "
        "момента публикации."
    ),
    "account_deleted": (
        "Аккаунт и все данные удалены: дневник, вес, профиль. "
        "Учётные записи об оплате сохранены, это требование закона. "
        "Нажми /start, если захочешь начать заново."
    ),
    "activity_sedentary": "Сидячий",
    "activity_light": "Лёгкая",
    "activity_moderate": "Умеренная",
    "activity_high": "Высокая",
    "onboarding_sex_female": "Женский",
    "onboarding_sex_male": "Мужской",
    "onboarding_params": (
        "Напиши: возраст, рост (см) и вес (кг) через пробел.\n"
        "Пример: 30 180 80\n\n"
        "Можно написать «Пропустить» - тогда возьму средние значения."
    ),
    "onboarding_goal_pick": "Выбери цель кнопкой ниже.",
    "onboarding_sex_pick": "Выбери пол кнопкой.",
    "onboarding_params_retry": (
        "Не разобрал. Напиши три числа: возраст, рост, вес.\n"
        "Пример: 30 180 80"
    ),
    "onboarding_params_range": (
        "Проверь числа: возраст 10-100, рост 80-250 см, вес 30-300 кг."
    ),
    "onboarding_activity_pick": "Выбери активность кнопкой ниже.",
    "onboarding_consent_no": (
        "Без согласия на обработку данных бот не может хранить дневник. "
        "Нажми «Согласен», если готов."
    ),
    "onboarding_done_photo": (
        "Пришли фото еды, и я покажу калории и БЖУ."
    ),
    "consent_agree": "Согласен",
    "consent_deny": "Не согласен",
    "photo_vision_failed": (
        "Не получилось распознать фото: все провайдеры не ответили.\n"
        "Это не перегрузка, а одна из причин: лимит бесплатного тарифа, "
        "гео-блок по IP или отказ модели.\n\n"
        "Что сделать: пришли фото ещё раз через минуту или напиши блюдо "
        "текстом (например 'плов 300 г')."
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
    "menu_week": "Week",
    "menu_weight": "Weight",
    "menu_advice": "Advice",
    "menu_profile": "Profile",
    "menu_tariff": "Tariff",
    "menu_export": "Export",
    "menu_repeat": "Repeat",
    "menu_help": "Help",
    "photo_progress": "Analyzing the photo. Usually 5-10 seconds.",
    "photo_not_food": (
        "This does not look like food. Send a photo of a dish or type "
        "what you ate."
    ),
    "weight_parse_error": "Could not parse the weight. Example: /weight 82.5",
    "weight_logged": "Weight logged: {kg:.1f} kg.",
    "reminders_help": (
        "Reminders: I nudge you if nothing is logged since the morning.\n\n"
        "/reminders on - switch on (default 12:00)\n"
        "/reminders 13:30 - change time\n"
        "/reminders off - switch off"
    ),
    "reminders_on": "Reminders switched on.",
    "reminders_off": "Reminders switched off.",
    "reminders_set": "I will remind at {time}.",
    "reminders_time_error": "Could not parse. Example: /reminders 13:30",
    "export_caption": (
        "Your data: {meals} meals, {weights} weigh-ins. "
        "The CSV opens in Excel, a JSON version is in the Mini App. "
        "Full deletion: /delete_me."
    ),
    "repeat_choose": (
        "What to repeat? Pick a meal from history: calories and contents "
        "move to today, without a photo or recognition."
    ),
    "repeat_empty": (
        "Nothing to repeat yet: add a meal first."
    ),
    "repeat_not_found": (
        "Meal not found. Open /repeat again."
    ),
    "barcode_not_found": (
        "Product not found by barcode. Send a photo or write the name "
        "and weight."
    ),
    "meal_saved": "Saved: {name}, {kcal:.0f} kcal. Diary updated.",
    "text_parse_error": (
        "Could not parse the text. Describe the dishes simpler or send "
        "a photo."
    ),
    "meal_saved_diary": "Saved to the diary.",
    "save_grams": "Save {g:.0f} g",
    "text_meal_card": (
        "{dish}\n"
        "Estimate: {kcal_min}-{kcal_max} kcal "
        "(from the description, portion about {grams:.0f} g)"
    ),
    "text_edit_hint": (
        "Write a correction, for example: 'pilaf 250 g, salad 150 g'."
    ),
    "product_card": (
        "{name}\n"
        "Brand: {brand}\n"
        "{kcal:.0f} kcal per {grams:.0f} g "
        "(per 100 g: {kcal_100g:.0f} kcal)\n"
        "Protein {protein:.1f} g | Fat {fat:.1f} g | "
        "Carbs {carbs:.1f} g\n"
        "Source: {source}"
    ),
    "product_unnamed": "product",
    "product_gone": "Product not found",
    "payment_done": "Pro is active. Thank you!",
    "payment_unknown": (
        "Payment received but not recognised. Contact support: /paysupport."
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
        "Today:\n"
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
    "not_now_done": "OK, staying on the free plan.",
    "day_saved": "Saved.\n",
    "stats_summary": (
        "Last {days} days:\n"
        "Average {avg} kcal per logged day, norm {norm}\n"
        "Logged days: {logged}, in goal: {in_goal}\n"
        "Best streak, days: {streak}"
    ),
    "stats_top": "Most calories from:",
    "stats_top_row": "- {dish}: {kcal} kcal",
    "stats_empty": "No entries in the last {days} days. Send a food photo.",
    "profile_card": (
        "Goal: {goal}\n"
        "Activity: {activity}\n"
        "Weight: {weight}\n"
        "Norm: {norm} kcal per day\n"
        "Plan: {tariff}\n\n"
        "Change your details: /start"
    ),
    "profile_weight": "{kg:.1f} kg",
    "profile_weight_unknown": "not set",
    "paywall_price_before": (
        "Price before payment: $2.99/month or $19.99/year. No trial with "
        "silent charge. Support and refunds: /paysupport."
    ),
    "privacy_note": (
        "Photos are not stored: the link is removed right after the "
        "analysis. Full account and data deletion: /delete_me. "
        "Policy: /privacy. Not medical advice."
    ),
    "privacy_not_published": (
        "The full data processing policy is in preparation: the operator "
        "and its details are being filled in and approved by the customer "
        "(draft: docs/27).\n\n"
        "In short: photos are not stored, the account and all data are "
        "deleted with /delete_me, and the bot gives no medical advice."
    ),
    "privacy_full": (
        "CalSnap personal data processing policy\n\n"
        "1. Operator: {operator}. Contact for requests: {contact}.\n"
        "2. Data processed: Telegram identifier, name and interface "
        "language; food photos, text meal descriptions, voice messages; "
        "profile parameters (sex, year of birth, height, weight, activity "
        "level, goal); food diary entries and weight history; the fact "
        "and details of payments (provider Telegram Stars).\n"
        "3. Purposes: recognising dishes and counting calories and "
        "macros, keeping the food diary, advice and reminders, checking "
        "the daily limit, processing payments.\n"
        "4. Legal basis: the user's consent given at bot start (the "
        "\"Agree\" button).\n"
        "5. Photos are not stored: the photo link is removed right after "
        "the analysis. Text and voice are used only to parse a meal.\n"
        "6. Where data is stored: on the operator's server ({location}), "
        "in a PostgreSQL database, transferred over an encrypted (TLS) "
        "connection.\n"
        "7. Who it is shared with: Telegram (bot message delivery), "
        "recognition providers ({providers}), the payment provider "
        "Telegram Stars. Cross-border transfer: {transborder}.\n"
        "8. Retention: until the account is deleted. The /delete_me "
        "command deletes the diary, weight and profile immediately; "
        "payment records are kept for the period required by law.\n"
        "9. User rights: export the data, correct it, delete it, "
        "withdraw consent with bot commands (/delete_me) or by "
        "contacting the operator ({contact}).\n"
        "10. CalSnap is not a medical service: all advice is "
        "nutritional, not medical. Consult a doctor for diets and "
        "conditions.\n"
        "11. Policy changes are published in the bot and take effect "
        "from the moment of publication."
    ),
    "account_deleted": (
        "Account and all data deleted: diary, weight, profile. "
        "Payment records are kept for accounting as required by law. "
        "Press /start if you want to begin again."
    ),
    "activity_sedentary": "Sedentary",
    "activity_light": "Light",
    "activity_moderate": "Moderate",
    "activity_high": "High",
    "onboarding_sex_female": "Female",
    "onboarding_sex_male": "Male",
    "onboarding_params": (
        "Write your age, height (cm) and weight (kg) separated by "
        "spaces.\nExample: 30 180 80\n\n"
        "Or write \"Skip\" and I will use average values."
    ),
    "onboarding_goal_pick": "Pick a goal with the button below.",
    "onboarding_sex_pick": "Pick your sex with the button.",
    "onboarding_params_retry": (
        "Could not parse. Write three numbers: age, height, weight.\n"
        "Example: 30 180 80"
    ),
    "onboarding_params_range": (
        "Check the numbers: age 10-100, height 80-250 cm, weight 30-300 kg."
    ),
    "onboarding_activity_pick": "Pick your activity with the button.",
    "onboarding_consent_no": (
        "Without consent to data processing the bot cannot keep a diary. "
        "Press \"Agree\" if you are ready."
    ),
    "onboarding_done_photo": (
        "Send a food photo and I will show calories and macros."
    ),
    "consent_agree": "Agree",
    "consent_deny": "Do not agree",
    "photo_vision_failed": (
        "Could not recognise the photo: no provider answered.\n"
        "It is not an overload: possible causes are free-tier limits, "
        "an IP geo-block or a model refusal.\n\n"
        "What to do: send the photo again in a minute or write the dish "
        "as text (e.g. 'pilaf 300 g')."
    ),
}

SUPPORTED = ("ru", "en")

# Множества ключей: тест проверяет, что оба языка покрыты одинаково
KEYS_RU = set(RU.keys())
KEYS_EN = set(EN.keys())


def normalize(lang: str | None) -> str:
    if lang and lang.lower().startswith("en"):
        return "en"
    return "ru"


def t(lang: str | None, key: str) -> str:
    catalog = EN if normalize(lang) == "en" else RU
    return catalog[key]


def fmt(lang: str | None, key: str, **kwargs) -> str:
    return t(lang, key).format(**kwargs)
