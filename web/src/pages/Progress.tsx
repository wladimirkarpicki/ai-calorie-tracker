import { useState } from "react";

import { api } from "../api";
import { Bars, Line } from "../components/charts";
import { Card, Kpi, shortDay, useLoad } from "../components/ui";

const loadProgress = async () => {
  const [month, weekly, trend, history] = await Promise.all([
    api.stats("month"),
    api.weekly(),
    api.weightTrend(),
    api.exportData(),
  ]);
  return { month, weekly, trend, history };
};

export function Progress() {
  const { data, error, reload } = useLoad(loadProgress);
  const [kg, setKg] = useState("");
  const [status, setStatus] = useState("");
  if (error) return <p className="notice">{error}</p>;
  if (!data) return <p className="muted">Loading...</p>;
  const { month, weekly, trend, history } = data;

  return (
    <>
      <div className="kpis">
        <Kpi label="Average, 30 days" value={`${month.avg_kcal}`} hint="kcal per day" />
        <Kpi label="Days within the norm" value={`${weekly.days_in_goal} / ${weekly.days_total}`} hint="this week" />
        <Kpi label="Average protein" value={`${Math.round(weekly.avg_protein_g)} g`} hint={`target ${weekly.protein_goal_g} g`} />
        <Kpi label="Days logged" value={`${weekly.days_full} / ${weekly.days_total}`} hint="this week" />
      </div>
      <Card title="Calories, last 30 days">
        <Bars data={month.bars.map((b) => ({ label: shortDay(b.day), value: b.kcal }))} target={month.norm_kcal} />
      </Card>
      <div className="columns">
        <Card title="Weight" note={trend.adjustment.reason}>
          <Line data={history.weights.map((w) => ({ label: shortDay(w.day), value: Number(w.kg) }))} unit="kg" />
          <form
            className="row"
            onSubmit={(event) => {
              event.preventDefault();
              api.addWeight(Number(kg)).then(
                () => {
                  setKg("");
                  setStatus("Weight saved.");
                  reload();
                },
                (reason: Error) => setStatus(reason.message),
              );
            }}
          >
            <input className="grow" aria-label="Weight today, kg" type="number" step="0.1" min={30} max={300} placeholder="Weight today, kg" value={kg} onChange={(e) => setKg(e.target.value)} />
            <button className="primary" disabled={!kg}>Log weight</button>
          </form>
          <p className="status" role="status">{status}</p>
        </Card>
        <Card title="This week" note={weekly.disclaimer}>
          <ul className="bullets">
            {[...weekly.tasks, ...trend.advice].map((t) => (
              <li key={t.code}>{t.text}</li>
            ))}
          </ul>
          <h3>Most frequent meals</h3>
          <ul className="list">
            {month.top.slice(0, 5).map((t) => (
              <li key={t.dish}>
                <span>{t.dish}</span>
                <span className="muted">{t.times} times</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
