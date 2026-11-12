/* Локализация Mini App: RU и EN. Только тут лежат тексты. */

export type Lang = "ru" | "en";

const RU = {
  app_name: "CalSnap",
  screen_today: "Сегодня",
  screen_add: "Добавить",
  screen_advice: "Советы",
  screen_stats: "Статистика",
  screen_profile: "Профиль",
  screen_tariff: "Тариф",
  hero_norm: "норма",
  hero_eaten: "съедено",
  hero_left: "осталось",
  macro_protein: "Белки",
  macro_fat: "Жиры",
  macro_carbs: "Углеводы",
  macro_alcohol: "Алкоголь",
  empty_title: "Сегодня пусто",
  empty_hint: "Пришли фото еды в чат, и я покажу ккал и БЖУ",
  empty_examples: "Примеры",
  example_1: "Плов с курицей, 620-710 ккал",
  example_2: "Омлет с 2 яйцами, 240-290 ккал",
  example_3: "Роллы Филадельфия, 450-520 ккал",
  add_photo: "Добавить фото",
  edit_meal: "Поправить",
  delete_meal: "Удалить",
  delete_confirm_title: "Удалить запись?",
  delete_confirm_yes: "Удалить",
  delete_confirm_no: "Отмена",
  limit_left: "Осталось распознаваний сегодня: {n}",
  limit_exhausted: "Лимит на сегодня исчерпан. Про апгрейд ниже.",
  tariff_free: "Free",
  tariff_pro_month: "Pro месяц",
  tariff_pro_year: "Pro год",
  price_month: "199 ₽/мес",
  price_year: "1 490 ₽/год",
  price_usd_month: "$2.99/mo",
  price_usd_year: "$19.99/yr",
  price_year_note: "выгоднее на 40%",
  upg_to_pro: "Оформить Pro",
  already_pro: "Pro активен",
  pay_note: "Оплата проходит в боте через Telegram Stars. Без молчаливого списания.",
  disclaimer: "Оценка по фото, не медицинский совет.",
  stats_period_day: "День",
  stats_period_week: "Неделя",
  stats_period_month: "Месяц",
  stats_avg: "В среднем в день",
  stats_days_in_goal: "Дней в цели",
  stats_streak: "Серия дней",
  stats_chart_label: "Калории по дням",
  stats_norm_line: "норма",
  profile_norm: "Дневная норма",
  profile_goal: "Цель",
  profile_activity: "Активность",
  profile_weight: "Вес",
  profile_lang: "Язык",
  profile_theme: "Тема",
  profile_privacy: "Приватность и удаление",
  profile_photo_ttl: "Фото удаляются через 24 часа",
  profile_delete: "Удалить аккаунт и данные",
  goal_loss: "Снизить вес",
  goal_keep: "Поддержать",
  goal_mass: "Набрать массу",
  activity_sedentary: "Сидячий",
  activity_light: "Лёгкая",
  activity_moderate: "Умеренная",
  activity_high: "Высокая",
  theme_light: "Светлая",
  theme_dark: "Тёмная",
  loading: "Загрузка",
  error_network: "Не получилось загрузить данные. Проверь связь.",
  error_retry: "Повторить",
  lang_ru: "Русский",
  lang_en: "English",
} as const;

const EN = {
  app_name: "CalSnap",
  screen_today: "Today",
  screen_add: "Add",
  screen_advice: "Advice",
  screen_stats: "Statistics",
  screen_profile: "Profile",
  screen_tariff: "Tariff",
  hero_norm: "norm",
  hero_eaten: "eaten",
  hero_left: "left",
  macro_protein: "Protein",
  macro_fat: "Fat",
  macro_carbs: "Carbs",
  macro_alcohol: "Alcohol",
  empty_title: "Today is empty",
  empty_hint: "Send a food photo in the chat and I will show calories and macros",
  empty_examples: "Examples",
  example_1: "Chicken pilaf, 620-710 kcal",
  example_2: "Omelette of 2 eggs, 240-290 kcal",
  example_3: "Philadelphia rolls, 450-520 kcal",
  add_photo: "Add photo",
  edit_meal: "Correct",
  delete_meal: "Delete",
  delete_confirm_title: "Delete the record?",
  delete_confirm_yes: "Delete",
  delete_confirm_no: "Cancel",
  limit_left: "Recognitions left today: {n}",
  limit_exhausted: "Today limit is exhausted. See the upgrade below.",
  tariff_free: "Free",
  tariff_pro_month: "Pro monthly",
  tariff_pro_year: "Pro yearly",
  price_month: "199 ₽/mo",
  price_year: "1 490 ₽/yr",
  price_usd_month: "$2.99/mo",
  price_usd_year: "$19.99/yr",
  price_year_note: "40% cheaper",
  upg_to_pro: "Get Pro",
  already_pro: "Pro is active",
  pay_note: "Payment happens in the bot via Telegram Stars. No silent charge.",
  disclaimer: "Photo estimate, not medical advice.",
  stats_period_day: "Day",
  stats_period_week: "Week",
  stats_period_month: "Month",
  stats_avg: "Average per day",
  stats_days_in_goal: "Days in goal",
  stats_streak: "Day streak",
  stats_chart_label: "Calories per day",
  stats_norm_line: "norm",
  profile_norm: "Daily norm",
  profile_goal: "Goal",
  profile_activity: "Activity",
  profile_weight: "Weight",
  profile_lang: "Language",
  profile_theme: "Theme",
  profile_privacy: "Privacy and deletion",
  profile_photo_ttl: "Photos are deleted after 24 hours",
  profile_delete: "Delete account and data",
  goal_loss: "Lose weight",
  goal_keep: "Maintain",
  goal_mass: "Gain mass",
  activity_sedentary: "Sedentary",
  activity_light: "Light",
  activity_moderate: "Moderate",
  activity_high: "High",
  theme_light: "Light",
  theme_dark: "Dark",
  loading: "Loading",
  error_network: "Failed to load data. Check the connection.",
  error_retry: "Retry",
  lang_ru: "Русский",
  lang_en: "English",
} as const;

const CATALOGS = { ru: RU, en: EN };

export type TKey = keyof typeof RU;

// переключение языка в Mini App (значение хранится в localStorage)
const LANG_KEY = "calsnap_lang";

export function currentLang(): Lang {
  const saved = typeof localStorage !== "undefined"
    ? localStorage.getItem(LANG_KEY)
    : null;
  return saved === "en" ? "en" : "ru";
}

export function switchLang(lang: Lang): Lang {
  if (typeof localStorage !== "undefined") {
    localStorage.setItem(LANG_KEY, lang);
  }
  return lang;
}

export function translate(lang: Lang, key: TKey, vars?: Record<string, string | number>): string {
  const value: string = CATALOGS[lang][key];
  if (!vars) return value;
  return value.replace(/\{(\w+)\}/g, (_, name: string) =>
    String(vars[name] ?? `{${name}}`));
}

export function detectLang(languageCode?: string): Lang {
  return languageCode && languageCode.toLowerCase().startsWith("en") ? "en" : "ru";
}
