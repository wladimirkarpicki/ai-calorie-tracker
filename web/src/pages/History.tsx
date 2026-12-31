import { useState } from "react";

import { api, parseUtc } from "../api";
import { Card, useLoad } from "../components/ui";

export function History() {
  const { data, error, reload } = useLoad(api.exportData);
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(25);
  if (error) return <p className="notice">{error}</p>;
  if (!data) return <p className="muted">Loading...</p>;

  const rows = [...data.meals]
    .sort((a, b) => parseUtc(b.eaten_at_utc).getTime() - parseUtc(a.eaten_at_utc).getTime())
    .map((m) => ({ ...m, title: m.items.filter((i) => !i.hidden).map((i) => i.dish).join(", ") }))
    .filter((m) => m.title.toLowerCase().includes(query.toLowerCase()));

  async function download() {
    const url = URL.createObjectURL(await api.exportCsv());
    const link = document.createElement("a");
    link.href = url;
    link.download = "meals.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <Card title="History" note={`${data.meals.length} meals in the diary.`}>
      <div className="row">
        <input className="grow" aria-label="Search meals" placeholder="Search meals" value={query} onChange={(e) => setQuery(e.target.value)} />
        <button type="button" onClick={() => void download()}>Export CSV</button>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>When</th><th>Meal</th><th>Source</th><th>kcal</th><th>P / F / C, g</th><th></th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, limit).map((m) => (
              <tr key={m.id}>
                <td>{parseUtc(m.eaten_at_utc).toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</td>
                <td>{m.title}</td>
                <td className="muted">{m.source}</td>
                <td>{Math.round((m.kcal_min + m.kcal_max) / 2)}</td>
                <td>{Math.round(Number(m.protein_g))} / {Math.round(Number(m.fat_g))} / {Math.round(Number(m.carbs_g))}</td>
                <td><button type="button" onClick={() => void api.remove(m.id).then(reload)}>Delete</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > limit ? <button type="button" onClick={() => setLimit(limit + 25)}>Show more</button> : null}
    </Card>
  );
}
