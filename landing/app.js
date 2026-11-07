/* CalSnap landing: переключение RU/EN. Без фреймворков. */

(function () {
  "use strict";

  var DICT = {
    ru: {
      nav: ["Как работает", "Возможности", "Тарифы", "Вопросы"],
      cta: "EN",
      heroEyebrow: "Telegram-бот + Mini App",
      heroTitle: "Сфотографируйте еду.<br />Остальное посчитаем мы.",
      heroLead:
        "CalSnap определяет калории и БЖУ по фото, ведёт дневник питания, считает норму под ваши параметры и работает как диетолог: советы за день, отчёт за неделю и понятные задачи.",
      heroCta1: "Открыть в Telegram",
      heroCta2: "Тарифы",
      heroNote:
        "Не медицинский сервис. Фото не хранятся: ссылка удаляется сразу после анализа.",
      how: "Как работает"
    },
    en: {
      nav: ["How it works", "Features", "Pricing", "FAQ"],
      cta: "RU",
      heroEyebrow: "Telegram bot + Mini App",
      heroTitle: "Snap your food.<br />We do the math.",
      heroLead:
        "CalSnap reads calories and macros from a photo, keeps a food diary, computes your norm and works like a nutritionist: daily advice, a weekly report and clear goals.",
      heroCta1: "Open in Telegram",
      heroCta2: "Pricing",
      heroNote:
        "Not a medical service. Photos are not stored: the link is removed right after the analysis.",
      how: "How it works"
    }
  };

  var lang = "ru";

  function setLang(next) {
    lang = next === "en" ? "en" : "ru";
    var d = DICT[lang];
    document.documentElement.lang = lang;
    document.getElementById("langBtn").textContent = d.cta;

    var nav = document.querySelectorAll(".site__nav a");
    for (var i = 0; i < nav.length; i += 1) {
      nav[i].textContent = d.nav[i];
    }

    document.querySelector(".eyebrow").textContent = d.heroEyebrow;
    document.querySelector(".hero__title").innerHTML = d.heroTitle;
    document.querySelector(".hero__lead").textContent = d.heroLead;
    document.querySelector(".hero__note").textContent = d.heroNote;
    document.querySelector("[href='#how'] .section__title")
      .textContent = d.how;

    var ctas = document.querySelectorAll(".hero__cta .btn");
    ctas[0].textContent = d.heroCta1;
    ctas[1].textContent = d.heroCta2;
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.getElementById("langBtn")
      .addEventListener("click", function () {
        setLang(lang === "ru" ? "en" : "ru");
      });
    setLang("ru");
  });
})();
