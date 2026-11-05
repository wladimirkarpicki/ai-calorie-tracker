/* Экран Статистика: переключатель периода, график по дням, агрегаты. */

import { useEffect, useState } from "react";
import { Card } from "../components/data";
import { PeriodTabs } from "../components/controls";
import { apiStats, type StatsPayload } from "../api";
import { translate, type Lang, type TKey } from "../i18n";

const PERIODS = [
  { value: "day", key: "stats_period_day" },
  { value: "week", key: "stats_period_week" },
  { value: "month", key: "stats_period_month" },
];

export function StatsScreen({ lang }: { lang: Lang }) {
  const t = (key: TKey) => translate(lang, key);
  const [period, setPeriod] = useState("week");
  const [data, setData] = useState<StatsPayload | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let alive = true;
    setError(false);
    apiStats(period)
      .then((payload) => { if (alive) setData(payload); })
      .catch(() => { if (alive) setError(true); });
    return () => { alive = false; };
  }, [period]);

  const options = PERIODS.map((p) => ({
    value: p.value,
    label: translate(lang, p.key as TKey),
  }));

  const max = data && data.bars.length > 0
    ? Math.max(...data.bars.map((b) => b.kcal), 1)
    : 1;

  return (
    <div className="screen">
      <header className="screen__header">
        <h1 className="screen__title">{t("screen_stats")}</h1>
        <PeriodTabs
          value={period}
          options={options}
          onChange={setPeriod}
          label={t("screen_stats")}
        />
      </header>

      {error ? (
        <Card><p role="alert">{t("error_network")}</p></Card>
      ) : null}

      {!data && !error ? (
        <Card><p className="screen__hint">{t("loading")}</p></Card>
      ) : null}

      {data && !error ? (
        <>
          <Card title={t("stats_chart_label")}>
            <div className="chart" role="img"
                 aria-label={`${t("stats_chart_label")}, ${t("stats_norm_line")}: ${data.norm_kcal}`}>
              {data.bars.map((bar) => {
                const over = data.norm_kcal > 0 && bar.kcal > data.norm_kcal;
                return (
                  <div key={bar.day} className="chart__col">
                    <div
                      className={`chart__bar${over ? " chart__bar--over" : ""}`}
                      style={{ height: `${Math.max((bar.kcal / max) * 100, 2)}%` }}
                      title={`${bar.day}: ${bar.kcal}`}
                    />
                    <span className="chart__label">{bar.day.slice(5)}</span>
                  </div>
                );
              })}
            </div>
            <hr className="chart__norm" />
            <p className="screen__hint">
              {t("stats_norm_line")}: {data.norm_kcal}
            </p>
          </Card>

          <Card>
            <div className="row">
              <span className="row__label">{t("stats_avg")}</span>
              <span>{data.avg_kcal}</span>
            </div>
            <div className="row">
              <span className="row__label">{t("stats_days_in_goal")}</span>
              <span>{data.days_in_goal}</span>
            </div>
            <div className="row">
              <span className="row__label">{t("stats_streak")}</span>
              <span>{data.streak}</span>
            </div>
          </Card>
        </>
      ) : null}
    </div>
  );
}
