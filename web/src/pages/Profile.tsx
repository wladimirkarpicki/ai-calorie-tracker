import { useState } from "react";

import { api, type ExportData } from "../api";
import { Card, Segmented, useLoad } from "../components/ui";

function Form({ profile, onSaved }: { profile: ExportData["profile"]; onSaved: () => void }) {
  const [sex, setSex] = useState(profile.sex ?? "male");
  const [birthYear, setBirthYear] = useState(String(profile.birth_year ?? ""));
  const [height, setHeight] = useState(String(profile.height_cm ?? ""));
  const [weight, setWeight] = useState(String(profile.weight_kg ?? ""));
  const [activity, setActivity] = useState(profile.activity ?? "light");
  const [goal, setGoal] = useState(profile.goal ?? "maintain");
  const [status, setStatus] = useState("");

  return (
    <form
      className="form"
      onSubmit={(event) => {
        event.preventDefault();
        api
          .saveProfile({
            sex,
            activity,
            goal,
            birth_year: Number(birthYear),
            height_cm: Number(height),
            weight_kg: Number(weight),
          })
          .then(
            () => {
              setStatus("Saved. The daily norm is recalculated.");
              onSaved();
            },
            (reason: Error) => setStatus(reason.message),
          );
      }}
    >
      <div className="field"><span>Sex</span><Segmented value={sex} onChange={setSex} options={[["male", "Male"], ["female", "Female"]]} /></div>
      <label>Year of birth<input type="number" min={1930} max={2015} required value={birthYear} onChange={(e) => setBirthYear(e.target.value)} /></label>
      <label>Height, cm<input type="number" min={80} max={250} required value={height} onChange={(e) => setHeight(e.target.value)} /></label>
      <label>Weight, kg<input type="number" step="0.1" min={30} max={300} required value={weight} onChange={(e) => setWeight(e.target.value)} /></label>
      <div className="field"><span>Activity</span>
        <Segmented value={activity} onChange={setActivity} options={[["sedentary", "Sedentary"], ["light", "Light"], ["moderate", "Moderate"], ["high", "High"]]} />
      </div>
      <div className="field"><span>Goal</span>
        <Segmented value={goal} onChange={setGoal} options={[["weight_loss", "Lose weight"], ["maintain", "Maintain"], ["mass", "Gain mass"]]} />
      </div>
      <button className="primary">Save</button>
      <p className="status" role="status">{status}</p>
    </form>
  );
}

export function Profile() {
  const { data, error, reload } = useLoad(api.exportData);
  if (error) return <p className="notice">{error}</p>;
  if (!data) return <p className="muted">Loading...</p>;
  return (
    <div className="columns">
      <Card title="Profile" note="Used for the daily calorie norm (Mifflin-St Jeor).">
        <Form profile={data.profile} onSaved={reload} />
      </Card>
      <Card title="Daily norm">
        <p className="big">{data.profile.norm_kcal ?? 2000} kcal</p>
        <p className="muted">Plan: {data.profile.tariff === "free" ? "Free, 5 meals a day" : "Pro"}</p>
      </Card>
    </div>
  );
}
