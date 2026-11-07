/* Корень Mini App: загрузка данных, тема, RU/EN, навигация. */

import { useEffect, useState } from "react";
import { TodayScreen, fetchToday } from "./screens/TodayScreen";
import { StatsScreen } from "./screens/StatsScreen";
import { ProfileScreen } from "./screens/ProfileScreen";
import { PaywallScreen } from "./screens/PaywallScreen";
import { AddMealScreen } from "./screens/AddMealScreen";
import { AdviceScreen } from "./screens/AdviceScreen";
import { WeekScreen } from "./screens/WeekScreen";
import { WeightScreen } from "./screens/WeightScreen";
import { IconCamera, IconChart, IconPlus, IconUser } from "./components/icons";
import { detectLang, type Lang } from "./i18n";import { applyTheme, initTelegram, webApp } from "./telegram";
import type { TodayPayload } from "./api";

const RUB_FIRST = true;

export default function App() {
  const [lang, setLang] = useState<Lang>("ru");

  const [scheme, setScheme] = useState<"light" | "dark">("light");
  const [screen, setScreen] = useState("today");
  const [payload, setPayload] = useState<TodayPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    const telegram = initTelegram();
    const initialLang = detectLang(telegram.lang);
    setLang(initialLang);
    setScheme(telegram.scheme);
    applyTheme(telegram.scheme);
    loadToday();
    // настройка темы в Telegram не рассылает события, читаем на старте
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function loadToday() {
    setLoading(true);
    setError(false);
    try {
      setPayload(await fetchToday());
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }

  function onSchemeChange(next: "light" | "dark") {
    setScheme(next);
    applyTheme(next);
    const header = getComputedStyle(document.documentElement)
      .getPropertyValue("--header-color")
      .trim();
    webApp()?.setHeaderColor(header || "var(--surface-page)");
  }

  return (
    <div style={{ minHeight: "100dvh", background: "var(--surface-page)" }}>
      {screen === "today" ? (
        <TodayScreen
          lang={lang}
          payload={payload}
          loading={loading}
          error={error}
          onRetry={loadToday}
        />
      ) : null}
      {screen === "add" ? <AddMealScreen lang={lang} /> : null}
      {screen === "week" ? <WeekScreen lang={lang} /> : null}
      {screen === "weight" ? <WeightScreen lang={lang} /> : null}
      {screen === "advice" ? <AdviceScreen lang={lang} /> : null}
      {screen === "stats" ? <StatsScreen lang={lang} /> : null}
      {screen === "profile" ? (
        <ProfileScreen
          lang={lang}
          scheme={scheme}
          onScheme={onSchemeChange}
          onOpenTariff={() => setScreen("tariff")}
        />
      ) : null}
      {screen === "tariff" ? (
        <PaywallScreen
          lang={lang}
          isPro={payload?.quota.tariff !== "free"}
          currency={RUB_FIRST ? "rub" : "usd"}
        />
      ) : null}

      <nav className="nav" aria-label={lang === "ru" ? "Навигация" : "Navigation"}>
        <button type="button"
          className={`nav__item${screen === "today" ? " nav__item--selected" : ""}`}
          aria-current={screen === "today" ? "page" : undefined}
          onClick={() => setScreen("today")}>
          <IconCamera />
          {lang === "ru" ? "Сегодня" : "Today"}
        </button>
        <button type="button"
          className={`nav__item${screen === "add" ? " nav__item--selected" : ""}`}
          aria-current={screen === "add" ? "page" : undefined}
          onClick={() => setScreen("add")}>
          <IconPlus />
          {lang === "ru" ? "Добавить" : "Add"}
        </button>
        <button type="button"
          className={`nav__item${screen === "week" ? " nav__item--selected" : ""}`}
          aria-current={screen === "week" ? "page" : undefined}
          onClick={() => setScreen("week")}>
          <IconChart />
          {lang === "ru" ? "Неделя" : "Week"}
        </button>
        <button type="button"
          className={`nav__item${screen === "weight" ? " nav__item--selected" : ""}`}
          aria-current={screen === "weight" ? "page" : undefined}
          onClick={() => setScreen("weight")}>
          <IconUser />
          {lang === "ru" ? "Вес" : "Weight"}
        </button>
        <button type="button"
          className={`nav__item${screen === "advice" ? " nav__item--selected" : ""}`}
          aria-current={screen === "advice" ? "page" : undefined}
          onClick={() => setScreen("advice")}>
          <IconChart />
          {lang === "ru" ? "Советы" : "Advice"}
        </button>
        <button type="button"
          className={`nav__item${screen === "stats" ? " nav__item--selected" : ""}`}
          aria-current={screen === "stats" ? "page" : undefined}
          onClick={() => setScreen("stats")}>
          <IconChart />
          {lang === "ru" ? "Статистика" : "Stats"}
        </button>
        <button type="button"
          className={`nav__item${screen === "profile" ? " nav__item--selected" : ""}`}
          aria-current={screen === "profile" ? "page" : undefined}
          onClick={() => setScreen("profile")}>
          <IconUser />
          {lang === "ru" ? "Профиль" : "Profile"}
        </button>
      </nav>
    </div>
  );
}
