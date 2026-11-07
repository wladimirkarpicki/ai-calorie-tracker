/* Экран Недели: отчёт за период + задачи от диетолога. */

import { useEffect, useState } from "react";
import { Card } from "../components/data";
import { apiWeekly, type WeeklyPayload } from "../api";
import { translate, type Lang, type TKey } from "../i18n";

export function WeekScreen({ lang }: { lang: Lang }) {
  const [data, setData] = useState<WeeklyPayload | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let alive = true;
    apiWeekly()
      .then((d) => { if (alive) setData(d); })
      .catch(() => { if (alive) setError(true); });
    return () => { alive = false; };
  }, []);

  const t = (key: TKey) => translate(lang, key);

  return (
    <div className="screen">
      <header className="screen__header">
        <h1 className="screen__title">{lang === "ru" ? "Неделя" : "Week"}</h1>
      </header>

      {error ? <Card><p role="alert">{t("error_network")}</p></Card> : null}
      {!data && !error ? (
        <Card><p className="screen__hint">{t("loading")}</p></Card>
      ) : null}

      {data && !error ? (
        <>
          <Card title={lang === "ru" ? "Отчёт" : "Report"}>
            <div className="row">
              <span className="row__label">
                {lang === "ru" ? "Средние ккал/день" : "Avg kcal/day"}</span>
              <span style={{ fontWeight: "var(--weight-bold)" }}>
                {Math.round(data.avg_kcal)} / {data.norm_kcal}
              </span>
            </div>
            <hr className="divider" />
            <div className="row">
              <span className="row__label">
                {lang === "ru" ? "Дней с записями" : "Logged days"}</span>
              <span>{data.days_full} / {data.days_total}</span>
            </div>
            <hr className="divider" />
            <div className="row">
              <span className="row__label">
                {lang === "ru" ? "Дней в цели" : "Days in goal"}</span>
              <span>{data.days_in_goal}</span>
            </div>
            <hr className="divider" />
            <div className="row">
              <span className="row__label">
                {lang === "ru" ? "Белок в среднем" : "Avg protein"}</span>
              <span>{Math.round(data.avg_protein_g)} / {data.protein_goal_g} г</span>
            </div>
            <hr className="divider" />
            <div className="row">
              <span className="row__label">
                {lang === "ru" ? "Лучшая серия" : "Best streak"}</span>
              <span>{data.best_streak}</span>
            </div>
          </Card>

          <Card title={lang === "ru" ? "Задачи на неделю" : "Weekly goals"}>
            <ul style={{ margin: 0, paddingLeft: "var(--space-lg)" }}>
              {data.tasks.map((task) => (
                <li key={task.code} style={{ marginBottom: "var(--space-xs)" }}>
                  {task.text}
                </li>
              ))}
            </ul>
          </Card>

          <p className="screen__hint">{data.disclaimer}</p>
        </>
      ) : null}
    </div>
  );
}
