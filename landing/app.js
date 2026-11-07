/* CalSnap landing: переключение RU/EN. Все секции переводятся целиком. */

(function () {
  "use strict";

  var RU = {
    pageTitle: "CalSnap: калории по фото и диетолог в Telegram",
    skip: "Перейти к содержанию",
    nav: ["Как работает", "Диетолог", "Тарифы", "Вопросы"],
    eyebrow: "Telegram-бот и Mini App",
    heroTitle: "Сфотографируйте еду.<br />Остальное посчитаем&nbsp;мы.",
    heroLead: "Калории и БЖУ по фото за секунды. Дневник без ручного ввода, недельный отчёт и советы, которые корректируют норму по вашему весу.",
    cta1: "Открыть в Telegram",
    cta2: "Тарифы от 0 ₽",
    heroNote: "Не медицинский сервис. Фото не хранятся.",
    proofAlt: "Пример переписки с ботом: фото блюда, ответ с калориями, дневной итог",
    bubblePhoto: "фото обеда",
    proofDish: "Плов с курицей",
    proofMeta: "оценка, порцию можно поправить",
    proofTotal: "Сегодня",
    howTitle: "Как работает",
    howSub: "Три шага, ни одной анкеты до ценности.",
    rail1h: "Сфотографируйте тарелку",
    rail1p: "Скиньте фото в чат. Одно или несколько. Если в кадре есть ложка или рука, оценка порции точнее.",
    rail2h: "Получите калории",
    rail2p: "Через несколько секунд: ккал, БЖУ и вес порции. Модель возвращает макросы по каждому компоненту.",
    rail3h: "Следите за прогрессом",
    rail3p: "Дневник и дневной итог считаются сами. Недельный отчёт и задачи приходят сами.",
    dietTitle: "Не трекер, а диетолог",
    dietSub: "Трекер показывает цифры. Диетолог говорит, что с ними делать.",
    dietLeadH: "Норма корректируется по вашему весу",
    dietLeadP: "Записываете weight раз в несколько дней. Если дефицит есть, а вес стоит две недели подряд, бот снижает норму на 10% и объясняет почему. Не угадывает: считает по вашим данным.",
    dietList: ["Миффлин-Сан Жеору по вашим параметрам", "Недельные задачи с измеримой целью", "Предупреждение о дисбалансе БЖУ"],
    cell1H: "Фото, текст, голос",
    cell1P: "Тремя способами: снимок тарелки, описание словами или голосовое сообщение.",
    cell2H: "Правка оценки",
    cell2P: "Половина порции, без масла, без соуса. Одно нажатие вместо ручного ввода.",
    cell3H: "Русский и английский",
    cell3P: "Два языка в боте и Mini App. Переключение в настройках.",
    cell4H: "Приватность",
    cell4P: "Фото не хранятся. Удаление аккаунта и данных одной командой.",
    pricingTitle: "Тарифы",
    pricingSub: "Цена до оплаты. Без молчаливых списаний.",
    freeName: "Free",
    freeList: ["5 распознаваний в день", "Дневник и дневной итог", "Базовая статистика"],
    freeCta: "Начать бесплатно",
    badge: "Выбор большинства",
    proName: "Pro",
    perYear: "/год",
    proList: ["Без дневного лимита", "Недельный отчёт и тренды", "Коррекция нормы по весу", "ИИ-рекомендации и задачи", "Экспорт дневника"],
    monthName: "Pro месяц",
    perMonth: "/мес",
    monthList: ["Все возможности Pro", "Отмена в один тап", "Без скрытых списаний"],
    proCta: "Оформить Pro",
    faqTitle: "Частые вопросы",
    q1s: "Насколько точен подсчёт по фото?",
    q1p: "Как и все подобные сервисы, мы оцениваем с погрешностью 20-40%. Поэтому показываем диапазон и просим проверить порцию. Свой бенчмарк публикуем.",
    q2s: "Куда деваются фото?",
    q2p: "Никуда. Ссылка на файл удаляется сразу после анализа. Аккаунт и данные удаляются командой /delete_me.",
    q3s: "Это медицинский сервис?",
    q3p: "Нет. Это нутриционные рекомендации. При заболеваниях и диетах консультируйтесь с врачом.",
    q4s: "Как оплатить?",
    q4p: "В Telegram: картой или Stars. Оплата проходит в защищённом окне, возврат через /paysupport.",
    closingTitle: "Первое фото сегодня",
    closingSub: "Одна минута, и дневник ведётся сам.",
    closingCta: "Открыть бота",
    footerLegal: "Не медицинский сервис. Фото не хранятся."
  };

  var EN = {
    pageTitle: "CalSnap: calories by photo and a dietician in Telegram",
    skip: "Skip to content",
    nav: ["How it works", "Dietician", "Pricing", "FAQ"],
    eyebrow: "Telegram bot and Mini App",
    heroTitle: "Snap your food.<br />We do the math.",
    heroLead: "Calories and macros from a photo in seconds. A diary without manual entry, a weekly report and advice that corrects your norm by your weight.",
    cta1: "Open in Telegram",
    cta2: "Plans from 0 ₽",
    heroNote: "Not a medical service. Photos are not stored.",
    proofAlt: "Example chat with the bot: food photo, calories answer, daily total",
    bubblePhoto: "lunch photo",
    proofDish: "Chicken pilaf",
    proofMeta: "estimate, the portion can be corrected",
    proofTotal: "Today",
    howTitle: "How it works",
    howSub: "Three steps, not one questionnaire before value.",
    rail1h: "Photograph the plate",
    rail1p: "Send a photo to the chat. One or several. If a spoon or your hand is in frame, the portion estimate is better.",
    rail2h: "Get the calories",
    rail2p: "In a few seconds: kcal, macros and portion weight. The model returns macros per component.",
    rail3h: "Track progress",
    rail3p: "The diary and daily total are counted for you. The weekly report and goals come by themselves.",
    dietTitle: "Not a tracker, a dietician",
    dietSub: "A tracker shows numbers. A dietician says what to do with them.",
    dietLeadH: "The norm is corrected by your weight",
    dietLeadP: "Log your weight every few days. If there is a deficit but the weight stands for two weeks, the bot lowers the norm by 10% and explains why. It does not guess: it counts by your data.",
    dietList: ["Mifflin-St Jeor by your parameters", "Weekly goals with a measurable target", "Warning about macro imbalance"],
    cell1H: "Photo, text, voice",
    cell1P: "Three ways: a shot of the plate, a written description or a voice message.",
    cell2H: "Correction",
    cell2P: "Half the portion, no oil, no sauce. One tap instead of manual entry.",
    cell3H: "Russian and English",
    cell3P: "Two languages in the bot and Mini App. Switch in settings.",
    cell4H: "Privacy",
    cell4P: "Photos are not stored. Account and data deletion with one command.",
    pricingTitle: "Pricing",
    pricingSub: "The price before payment. No silent charges.",
    freeName: "Free",
    freeList: ["5 recognitions per day", "Diary and daily total", "Basic statistics"],
    freeCta: "Start free",
    badge: "Most chosen",
    proName: "Pro",
    perYear: "/year",
    proList: ["No daily limit", "Weekly report and trends", "Norm correction by weight", "AI advice and goals", "Diary export"],
    monthName: "Pro monthly",
    perMonth: "/mo",
    monthList: ["All Pro features", "Cancel in one tap", "No silent charges"],
    proCta: "Get Pro",
    faqTitle: "Frequently asked",
    q1s: "How accurate is the photo count?",
    q1p: "Like all such services, we estimate with a 20-40% error. So we show a range and ask you to check the portion. We publish our benchmark.",
    q2s: "Where do the photos go?",
    q2p: "Nowhere. The file link is removed right after the analysis. Account and data are deleted with /delete_me.",
    q3s: "Is this a medical service?",
    q3p: "No. These are nutritional recommendations. Consult a doctor for diseases and diets.",
    q4s: "How to pay?",
    q4p: "In Telegram: by card or Stars. Payment happens in a secure window, refund via /paysupport.",
    closingTitle: "First photo today",
    closingSub: "One minute and the diary keeps itself.",
    closingCta: "Open the bot",
    footerLegal: "Not a medical service. Photos are not stored."
  };

  var state = { lang: "ru" };

  function set(key, value) {
    var el = document.querySelector('[data-i18n="' + key + '"]');
    if (el) el.innerHTML = value;
  }

  function setList(key, values) {
    var items = document.querySelectorAll('[data-i18n-list="' + key + '"]');
    items.forEach(function (el, i) {
      if (values[i] !== undefined) el.innerHTML = values[i];
    });
  }

  function apply(lang) {
    state.lang = lang;
    var d = lang === "en" ? EN : RU;
    document.documentElement.lang = lang;
    document.getElementById("langBtn").textContent = lang === "ru" ? "EN" : "RU";
    set("skip", d.skip);
    set("pageTitle", d.pageTitle);
    document.querySelector(".proof").setAttribute("aria-label", d.proofAlt);
    var nav = document.querySelectorAll(".site__nav a");
    nav.forEach(function (a, i) { a.textContent = d.nav[i]; });
    set("eyebrow", d.eyebrow);
    set("heroTitle", d.heroTitle);
    set("heroLead", d.heroLead);
    set("cta1", d.cta1);
    set("cta2", d.cta2);
    set("heroNote", d.heroNote);
    set("bubblePhoto", d.bubblePhoto);
    set("proofDish", d.proofDish);
    set("proofMeta", d.proofMeta);
    set("proofTotal", d.proofTotal);
    set("howTitle", d.howTitle);
    set("howSub", d.howSub);
    set("rail1h", d.rail1h); set("rail1p", d.rail1p);
    set("rail2h", d.rail2h); set("rail2p", d.rail2p);
    set("rail3h", d.rail3h); set("rail3p", d.rail3p);
    set("dietTitle", d.dietTitle);
    set("dietSub", d.dietSub);
    set("dietLeadH", d.dietLeadH);
    set("dietLeadP", d.dietLeadP);
    setList("dietList", d.dietList);
    set("cell1H", d.cell1H); set("cell1P", d.cell1P);
    set("cell2H", d.cell2H); set("cell2P", d.cell2P);
    set("cell3H", d.cell3H); set("cell3P", d.cell3P);
    set("cell4H", d.cell4H); set("cell4P", d.cell4P);
    set("pricingTitle", d.pricingTitle);
    set("pricingSub", d.pricingSub);
    set("freeName", d.freeName);
    setList("freeList", d.freeList);
    set("freeCta", d.freeCta);
    set("badge", d.badge);
    set("proName", d.proName);
    set("perYear", d.perYear);
    setList("proList", d.proList);
    set("monthName", d.monthName);
    set("perMonth", d.perMonth);
    setList("monthList", d.monthList);
    set("proCta", d.proCta);
    set("faqTitle", d.faqTitle);
    set("q1s", d.q1s); set("q1p", d.q1p);
    set("q2s", d.q2s); set("q2p", d.q2p);
    set("q3s", d.q3s); set("q3p", d.q3p);
    set("q4s", d.q4s); set("q4p", d.q4p);
    set("closingTitle", d.closingTitle);
    set("closingSub", d.closingSub);
    set("closingCta", d.closingCta);
    set("footerLegal", d.footerLegal);
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.getElementById("langBtn").addEventListener("click", function () {
      apply(state.lang === "ru" ? "en" : "ru");
    });
    apply("ru");
  });
})();
