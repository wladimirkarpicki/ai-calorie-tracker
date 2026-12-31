import { api, parseUtc, type Meal } from "../api";
import { Bars } from "../components/charts";
import { Card, Kpi, shortDay, useLoad } from "../components/ui";
import { AddMeal } from "./AddMeal";

const loadDashboard = async () => {
  const [today, week, advice, trend, features, history] = await Promise.all([
    api.today(),
    api.stats("week"),
    api.advice(),
    api.weightTrend(),
    api.features(),
    api.exportData(),
  ]);
  return { today, week, advice, trend, features, history };
};

export function Dashboard() {
  const { data, error, reload } = useLoad(loadDashboard);
  if (error) return <p className="notice">{error}</p>;
  if (!data) return <p className="muted">Loading...</p>;
  const { today, week, advice, trend, features, history } = data;

  const seen = new Set<string>();
  const recent: Meal[] = [...history.meals]
    .reverse()
    .map((m) => ({
      id: m.id,
      dish: m.items.find((i) => !i.hidden)?.dish ?? "Meal",
      kcal_min: m.kcal_min,
      kcal_max: m.kcal_max,
      grams: 0,
      protein_g: Number(m.protein_g),
      fat_g: Number(m.fat_g),
      carbs_g: Number(m.carbs_g),
      eaten_at: m.eaten_at_utc,
      source: m.source,
    }))
    .filter((m) => !seen.has(m.dish) && Boolean(seen.add(m.dish)))
    .slice(0, 5);

  const macros: [string, number, number, string][] = [
    ["Protein", today.protein_g, (today.norm_kcal * 0.3) / 4, "protein"],
    ["Fat", today.fat_g, (today.norm_kcal * 0.3) / 9, "fat"],
    ["Carbs", today.carbs_g, (today.norm_kcal * 0.4) / 4, "carbs"],
  ];

  return (
    <>
      <div className="kpis">
        <Kpi label="Eaten today" value={`${today.eaten}`} hint="kcal" />
        <Kpi
          label={today.left < 0 ? "Over the norm" : "Left today"}
          value={`${Math.abs(today.left)}`}
          hint={`of ${today.norm_kcal} kcal`}
          warn={today.left < 0}
        />
        <Kpi label="Protein" value={`${Math.round(today.protein_g)} g`} hint={`target ${Math.round(macros[0][2])} g`} />
        <Kpi label="Streak" value={`${week.streak}`} hint="days within the norm" />
        <Kpi
          label="Weight"
          value={trend.last_kg ? `${trend.last_kg} kg` : "-"}
          hint={`${trend.trend.weekly_change_kg > 0 ? "+" : ""}${trend.trend.weekly_change_kg} kg this week`}
        />
      </div>

      <div className="columns">
        <Card title="Today" note="Every meal logged since midnight.">
          {today.meals.length === 0 ? <p className="muted">Nothing logged yet.</p> : null}
          <ul className="list">
            {today.meals.map((meal) => (
              <li key={meal.id}>
                <span>
                  {meal.dish}
                  <small className="muted">
                    {parseUtc(meal.eaten_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                    {" · "}
                    {meal.source}
                  </small>
                </span>
                <span>
                  {meal.kcal_min === meal.kcal_max ? meal.kcal_min : `${meal.kcal_min} to ${meal.kcal_max}`} kcal
                </span>
                <button type="button" onClick={() => void api.remove(meal.id).then(reload)}>Delete</button>
              </li>
            ))}
          </ul>
          <div className="macros">
            {macros.map(([label, value, target, tone]) => (
              <div key={label}>
                <div className="macros__head">
                  <span>{label}</span>
                  <span className="muted">{Math.round(value)} of {Math.round(target)} g</span>
                </div>
                <div className="meter">
                  <span className={`meter__fill meter__fill--${tone}`} style={{ width: `${Math.min(100, (value / target) * 100)}%` }} />
                </div>
              </div>
            ))}
          </div>
        </Card>
        <AddMeal recognition={features.recognition} recent={recent} onAdded={reload} />
      </div>

      <div className="columns">
        <Card title="Last 7 days" note={`Average ${week.avg_kcal} kcal, ${week.days_in_goal} days within the norm.`}>
          <Bars data={week.bars.map((b) => ({ label: shortDay(b.day), value: b.kcal }))} target={week.norm_kcal} />
        </Card>
        <Card title="Advice for today">
          <ul className="bullets">
            {advice.advice.map((a) => (
              <li key={a.code}>{a.text}</li>
            ))}
          </ul>
          {advice.advice.length === 0 ? <p className="muted">You are on track today.</p> : null}
        </Card>
      </div>
    </>
  );
}
