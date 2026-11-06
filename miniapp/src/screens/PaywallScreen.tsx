/* Экран Тариф: цена до оплаты, тарифные карточки, дисклеймер,
   никакого молчаливого триала (docs/03, docs/05). */

import { useState } from "react";
import { Card, PlanCard } from "../components/data";
import { Button } from "../components/controls";
import { TonPaymentSection } from "./TonPaymentSection";
import { translate, type Lang, type TKey } from "../i18n";
import { webApp } from "../telegram";

export function PaywallScreen({
  lang,
  isPro,
  currency,
}: {
  lang: Lang;
  isPro: boolean;
  currency: "rub" | "usd";
}) {
  const t = (key: TKey) => translate(lang, key);
  const [selected, setSelected] = useState("year");

  const monthPrice = currency === "rub" ? t("price_month") : t("price_usd_month");
  const yearPrice = currency === "rub" ? t("price_year") : t("price_usd_year");

  function pay() {
    const app = webApp();
    app?.HapticFeedback?.impactOccurred("medium");
    // Оплата проходит через бота (invoice в Stars или лендинг),
    // здесь показываем выбор и передаём управление боту.
    app?.openTelegramLink("https://t.me/calsnap_bot");
  }

  return (
    <div className="screen">
      <header className="screen__header">
        <h1 className="screen__title">{t("screen_tariff")}</h1>
        <span className="screen__hint">{isPro ? t("already_pro") : t("tariff_free")}</span>
      </header>

      <Card>
        <p className="screen__hint">{t("pay_note")}</p>
        <ul className="empty__examples" style={{ marginTop: "var(--space-md)" }}>
          <li className="empty__example">
            <span>{lang === "ru" ? "распознавания в день" : "recognitions per day"}</span>
            <span>{currency === "rub" ? "5 / без лимита" : "5 / no limit"}</span>
          </li>
          <li className="empty__example">
            <span>{lang === "ru" ? "статистика за период" : "period statistics"}</span>
            <span>{lang === "ru" ? "7 дней / всё" : "7 days / all"}</span>
          </li>
          <li className="empty__example">
            <span>{lang === "ru" ? "ИИ-рекомендации" : "AI advice"}</span>
            <span>{lang === "ru" ? "нет / есть" : "no / yes"}</span>
          </li>
        </ul>
      </Card>

      <PlanCard
        title={t("tariff_pro_month")}
        price={monthPrice}
        selected={selected === "month"}
        onSelect={() => setSelected("month")}
        action={t("upg_to_pro")}
        onAction={pay}
      />

      <PlanCard
        title={t("tariff_pro_year")}
        price={yearPrice}
        note={t("price_year_note")}
        selected={selected === "year"}
        onSelect={() => setSelected("year")}
        action={t("upg_to_pro")}
        onAction={pay}
      />

      <TonPaymentSection
        lang={lang}
        plan={selected === "year" ? "pro_year" : "pro_month"}
      />

      <p className="screen__hint">{t("disclaimer")}</p>

      {!isPro ? null : (
        <Button variant="secondary" onClick={() => undefined}>
          {t("already_pro")}
        </Button>
      )}
    </div>
  );
}
