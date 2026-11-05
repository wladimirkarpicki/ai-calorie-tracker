/* Экран Сегодня: hero ring, макросы, лимит, список приёмов,
   пустое состояние с примерами (docs/13). */

import { useMemo, useState } from "react";
import { CalorieRing, Card, LimitBadge, MacroBar, MealCard } from "../components/data";
import { Button } from "../components/controls";
import { IconCamera } from "../components/icons";
import { apiToday, type TodayPayload } from "../api";
import { translate, type Lang, type TKey } from "../i18n";
import { webApp } from "../telegram";

function examples(lang: Lang): [string, string][] {
  return [
    [translate(lang, "example_1"), "620-710"],
    [translate(lang, "example_2"), "240-290"],
    [translate(lang, "example_3"), "450-520"],
  ];
}

export function TodayScreen({
  lang,
  payload,
  loading,
  error,
  onRetry,
}: {
  lang: Lang;
  payload: TodayPayload | null;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
}) {
  const t = (key: TKey) => translate(lang, key);
  const [confirmDelete, setConfirmDelete] = useState<number | null>(null);

  const macros = useMemo(() => {
    if (!payload) return { protein: 0, fat: 0, carbs: 0, targets: [90, 70, 250] };
    return {
      protein: Math.round(payload.protein_g),
      fat: Math.round(payload.fat_g),
      carbs: Math.round(payload.carbs_g),
      targets: [
        Math.round(payload.norm_kcal * 0.3 / 4),
        Math.round(payload.norm_kcal * 0.3 / 9),
        Math.round(payload.norm_kcal * 0.45 / 4),
      ] as const,
    };
  }, [payload]);

  function openChatForPhoto() {
    const app = webApp();
    if (app) {
      app.openTelegramLink("https://t.me/calsnap_bot");
      app.HapticFeedback?.impactOccurred("light");
    }
  }

  if (error) {
    return (
      <div className="screen">
        <Card>
          <p role="alert">{t("error_network")}</p>
          <Button variant="secondary" onClick={onRetry}>{t("error_retry")}</Button>
        </Card>
      </div>
    );
  }

  if (loading || !payload) {
    return (
      <div className="screen">
        <h1 className="screen__title">{t("screen_today")}</h1>
        <CalorieRing eaten={0} norm={1} loading />
      </div>
    );
  }

  const quota = payload.quota;
  const exhausted = quota.limit > 0 && quota.limit - quota.used <= 0;

  return (
    <div className="screen">
      <header className="screen__header">
        <h1 className="screen__title">{t("screen_today")}</h1>
        <LimitBadge
          used={quota.used}
          limit={quota.limit}
          left={Math.max(quota.limit - quota.used, 0)}
          exhausted={exhausted}
        />
      </header>

      <Card>
        <CalorieRing eaten={payload.eaten} norm={payload.norm_kcal} />
        <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-md)",
                      marginTop: "var(--space-lg)" }}>
          <MacroBar label={t("macro_protein")} value={macros.protein}
                    target={macros.targets[0]} colorVar="var(--viz-protein)" />
          <MacroBar label={t("macro_fat")} value={macros.fat}
                    target={macros.targets[1]} colorVar="var(--viz-fat)" />
          <MacroBar label={t("macro_carbs")} value={macros.carbs}
                    target={macros.targets[2]} colorVar="var(--viz-carbs)" />
        </div>
        <p className="screen__hint" style={{ marginTop: "var(--space-md)" }}>
          {t("disclaimer")}
        </p>
      </Card>

      <Button onClick={openChatForPhoto} full>
        <IconCamera size={18} />
        {t("add_photo")}
      </Button>

      <Card title={t("screen_today")}>
        {payload.meals.length === 0 ? (
          <div className="empty">
            <h3 className="empty__title">{t("empty_title")}</h3>
            <p className="empty__hint">{t("empty_hint")}</p>
            <ul className="empty__examples">
              {examples(lang).map(([dish, kcal]) => (
                <li key={dish} className="empty__example">
                  <span>{dish}</span>
                  <span>{kcal} kcal</span>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          payload.meals.map((meal) => (
            <div key={meal.id}>
              <MealCard
                dish={meal.dish}
                kcalRange={`${meal.kcal_min}-${meal.kcal_max}`}
                grams={meal.grams}
                eatenAt={new Date(meal.eaten_at).toLocaleTimeString(lang, {
                  hour: "2-digit",
                  minute: "2-digit",
                })}
                lowConfidence={meal.status === "recognized" && meal.kcal_max - meal.kcal_min > 120}
                onEdit={() => setConfirmDelete(null)}
                onDelete={() => setConfirmDelete(
                  confirmDelete === meal.id ? null : meal.id
                )}
              />
              {confirmDelete === meal.id ? (
                <div role="alertdialog" aria-label={t("delete_confirm_title")}
                     style={{ display: "flex", gap: "var(--space-sm)",
                              padding: "var(--space-sm) 0" }}>
                  <strong>{t("delete_confirm_title")}</strong>
                  <Button variant="destructive"
                    onClick={() => setConfirmDelete(null)}>
                    {t("delete_confirm_yes")}
                  </Button>
                  <Button variant="secondary" onClick={() => setConfirmDelete(null)}>
                    {t("delete_confirm_no")}
                  </Button>
                </div>
              ) : null}
            </div>
          ))
        )}
      </Card>

      {exhausted ? (
        <Card title={t("tariff_pro_month")}>
          <p className="screen__hint">{t("limit_exhausted")}</p>
          <p className="screen__hint">{t("pay_note")}</p>
        </Card>
      ) : null}
    </div>
  );
}

export async function fetchToday(): Promise<TodayPayload> {
  return apiToday();
}
