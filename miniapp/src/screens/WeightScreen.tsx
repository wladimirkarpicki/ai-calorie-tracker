/* Экран Веса: запись веса и тренд с рекомендацией корректировки нормы. */

import { useEffect, useState } from "react";
import { Button } from "../components/controls";
import { Card } from "../components/data";
import { apiAddWeight, apiWeightTrend, type WeightTrendPayload } from "../api";
import { translate, type Lang, type TKey } from "../i18n";
import { IconArrowDown, IconArrowFlat, IconArrowUp } from "../components/icons";

export function WeightScreen({ lang }: { lang: Lang }) {
  const t = (key: TKey) => translate(lang, key);
  const [data, setData] = useState<WeightTrendPayload | null>(null);
  const [kg, setKg] = useState("");
  const [status, setStatus] = useState<"idle" | "loading" | "error" | "done">("idle");

  function load() {
    apiWeightTrend()
      .then(setData)
      .catch(() => null);
  }

  useEffect(() => { load(); }, []);

  async function save() {
    const value = Number.parseFloat(kg.replace(",", "."));
    if (!Number.isFinite(value) || value < 30 || value > 300) {
      setStatus("error");
      return;
    }
    setStatus("loading");
    try {
      setData(await apiAddWeight(value));
      setStatus("done");
      setKg("");
    } catch {
      setStatus("error");
    }
  }

  const direction = data?.trend.direction;

  return (
    <div className="screen">
      <header className="screen__header">
        <h1 className="screen__title">{lang === "ru" ? "Вес" : "Weight"}</h1>
      </header>

      <Card title={lang === "ru" ? "Записать вес" : "Log weight"}>
        <label className="row__label" htmlFor="weight-input">
          {lang === "ru" ? "Вес, кг" : "Weight, kg"}
        </label>
        <input
          id="weight-input"
          className="input"
          inputMode="decimal"
          value={kg}
          placeholder="82.5"
          onChange={(e) => setKg(e.target.value)}
        />
        <Button onClick={save} loading={status === "loading"}
                disabled={kg.trim().length === 0}>
          {lang === "ru" ? "Записать" : "Save"}
        </Button>
        {status === "done" ? (
          <p role="status">{lang === "ru" ? "Записано" : "Saved"}</p>
        ) : null}
        {status === "error" ? (
          <p role="alert">{t("error_network")}</p>
        ) : null}
      </Card>

      {data ? (
        <Card title={lang === "ru" ? "Тренд" : "Trend"}>
          <div className="row">
            <span className="row__label">
              {lang === "ru" ? "Замеров" : "Measurements"}</span>
            <span>{data.points}</span>
          </div>
          <hr className="divider" />
          <div className="row">
            <span className="row__label">
              {lang === "ru" ? "Последний вес" : "Last weight"}</span>
            <span>
              {data.last_kg
                ? `${data.last_kg.toFixed(1)} ${lang === "ru" ? "кг" : "kg"}`
                : "-"}
            </span>
          </div>
          <hr className="divider" />
          <div className="row">
            <span className="row__label">
              {lang === "ru" ? "Изменение за неделю" : "Weekly change"}</span>
            <span>
              {direction === "down" ? <IconArrowDown /> : null}
              {direction === "up" ? <IconArrowUp /> : null}
              {direction === "flat" ? <IconArrowFlat /> : null}
              {" "}
              {data.trend.weekly_change_pct > 0 ? "+" : ""}
              {data.trend.weekly_change_pct.toFixed(2)}% (
              {data.trend.weekly_change_kg > 0 ? "+" : ""}
              {data.trend.weekly_change_kg.toFixed(2)} кг)
            </span>
          </div>
          <hr className="divider" />
          <div className="row">
            <span className="row__label">
              {lang === "ru" ? "Недель мимо цели" : "Weeks off target"}</span>
            <span>{data.trend.weeks_off_target}</span>
          </div>
          <p className="screen__hint" style={{ marginTop: "var(--space-md)" }}>
            {data.adjustment.reason}
          </p>
          {data.advice.map((item) => (
            <p key={item.code} className="screen__hint">
              {item.text}
            </p>
          ))}
          <p className="screen__hint">{data.disclaimer}</p>
        </Card>
      ) : null}
    </div>
  );
}
