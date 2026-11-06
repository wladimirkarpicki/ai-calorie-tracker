/* Экран Профиль: норма, цель, активность, вес, язык, тема, приватность. */

import { useEffect, useState } from "react";
import { Card } from "../components/data";
import { Button, ProfileRow, Select } from "../components/controls";
import { apiProfile, apiUpdateProfile, type ProfilePayload } from "../api";
import { translate, type Lang, type TKey } from "../i18n";
import { applyTheme } from "../telegram";

const GOALS = [
  { value: "weight_loss", key: "goal_loss" },
  { value: "maintain", key: "goal_keep" },
  { value: "mass", key: "goal_mass" },
];

const ACTIVITIES = [
  { value: "sedentary", key: "activity_sedentary" },
  { value: "light", key: "activity_light" },
  { value: "moderate", key: "activity_moderate" },
  { value: "high", key: "activity_high" },
];

export function ProfileScreen({
  lang,
  scheme,
  onScheme,
  onOpenTariff,
}: {
  lang: Lang;
  scheme: "light" | "dark";
  onScheme: (scheme: "light" | "dark") => void;
  onOpenTariff: () => void;
}) {
  const t = (key: TKey) => translate(lang, key);
  const [data, setData] = useState<ProfilePayload | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let alive = true;
    apiProfile()
      .then((payload) => { if (alive) setData(payload); })
      .catch(() => { if (alive) setError(true); });
    return () => { alive = false; };
  }, []);

  async function save(patch: Record<string, unknown>) {
    if (!data) return;
    const updated = await apiUpdateProfile(patch);
    setData(updated);
  }

  function toOptions(items: { value: string; key: string }[]) {
    return items.map((i) => ({ value: i.value, label: translate(lang, i.key as TKey) }));
  }

  return (
    <div className="screen">
      <header className="screen__header">
        <h1 className="screen__title">{t("screen_profile")}</h1>
      </header>

      {error ? <Card><p role="alert">{t("error_network")}</p></Card> : null}
      {!data && !error ? <Card><p className="screen__hint">{t("loading")}</p></Card> : null}

      {data && !error ? (
        <>
          <Card title={t("profile_norm")}>
            <div className="row">
              <span className="row__label">{t("profile_norm")}</span>
              <span style={{ fontWeight: "var(--weight-bold)" }}>
                {data.norm_kcal} kcal
              </span>
            </div>
          </Card>

          <Card>
            <ProfileRow label={t("profile_goal")}>
              <Select
                value={data.goal}
                options={toOptions(GOALS)}
                onChange={(goal) => save({ goal })}
                label={t("profile_goal")}
              />
            </ProfileRow>
            <hr className="divider" />
            <ProfileRow label={t("profile_activity")}>
              <Select
                value={data.activity}
                options={toOptions(ACTIVITIES)}
                onChange={(activity) => save({ activity })}
                label={t("profile_activity")}
              />
            </ProfileRow>
          </Card>

          <Card title={t("profile_lang") + " / " + t("profile_theme")}>
            <ProfileRow label={t("profile_lang")}>
              <Select
                value={lang}
                options={[
                  { value: "ru", label: t("lang_ru") },
                  { value: "en", label: t("lang_en") },
                ]}
                onChange={() => undefined}
                label={t("profile_lang")}
              />
            </ProfileRow>
            <hr className="divider" />
            <ProfileRow label={t("profile_theme")}>
              <Select
                value={scheme}
                options={[
                  { value: "light", label: t("theme_light") },
                  { value: "dark", label: t("theme_dark") },
                ]}
                onChange={(value) => {
                  const next = value === "dark" ? "dark" : "light";
                  applyTheme(next);
                  onScheme(next);
                }}
                label={t("profile_theme")}
              />
            </ProfileRow>
          </Card>

          <Card title={t("screen_tariff")}>
            <p className="screen__hint">{t("pay_note")}</p>
            <Button onClick={onOpenTariff}>
              {t("screen_tariff")}
            </Button>
          </Card>

          <Card title={t("profile_privacy")}>
            <p className="screen__hint">{t("profile_photo_ttl")}</p>
            <Button
              variant="destructive"
              onClick={() => undefined}
            >
              {t("profile_delete")}
            </Button>
          </Card>
        </>
      ) : null}
    </div>
  );
}
