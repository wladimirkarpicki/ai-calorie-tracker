import type { ReactNode } from "react";
import { useCallback, useEffect, useState } from "react";

export function Card({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="card">
      <header className="card__head">
        <h2>{title}</h2>
        {note ? <p className="muted">{note}</p> : null}
      </header>
      {children}
    </section>
  );
}

export function Kpi({ label, value, hint, warn }: { label: string; value: string; hint?: string; warn?: boolean }) {
  return (
    <div className="kpi">
      <span className="muted">{label}</span>
      <strong className={warn ? "warn" : undefined}>{value}</strong>
      {hint ? <span className="kpi__hint">{hint}</span> : null}
    </div>
  );
}

export function Segmented<T extends string>({
  options,
  value,
  onChange,
}: {
  options: [T, string][];
  value: T;
  onChange: (next: T) => void;
}) {
  return (
    <div className="segmented" role="group">
      {options.map(([key, label]) => (
        <button type="button" key={key} aria-pressed={key === value} onClick={() => onChange(key)}>
          {label}
        </button>
      ))}
    </div>
  );
}

export function useLoad<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    load().then(
      (next) => {
        setData(next);
        setError("");
      },
      (reason: Error) => setError(reason.message),
    );
    // the loader is defined once per page
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(reload, [reload]);
  return { data, error, reload };
}

export const shortDay = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" });
