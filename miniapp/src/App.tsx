/* Корень Mini App: загрузка данных, тема, RU/EN, навигация. */

import { useEffect, useState } from "react";
import { TodayScreen, fetchToday } from "./screens/TodayScreen";
import { StatsScreen } from "./screens/StatsScreen";
import { ProfileScreen } from "./screens/ProfileScreen";
import { PaywallScreen } from "./screens/PaywallScreen";
import { IconCamera, IconChart, IconPlus, IconUser } from "./components/icons";
import { detectLang, type Lang } from "./i18n";
import { applyTheme, initTelegram, webApp } from "./telegram";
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
      {screen === "stats" ? <StatsScreen lang={lang} /> : null}
      {screen === "profile" ? (
        <ProfileScreen lang={lang} scheme={scheme} onScheme={onSchemeChange} />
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
          className={`nav__item${screen === "stats" ? " nav__item--selected" : ""}`}
          aria-current={screen === "stats" ? "page" : undefined}
          onClick={() => setScreen("stats")}>
          <IconChart />
          {lang === "ru" ? "Статистика" : "Stats"}
        </button>
        <button type="button"
          className={`nav__item${screen === "tariff" ? " nav__item--selected" : ""}`}
          aria-current={screen === "tariff" ? "page" : undefined}
          onClick={() => setScreen("tariff")}>
          <IconPlus />
          {lang === "ru" ? "Тариф" : "Tariff"}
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

export { setLang };
