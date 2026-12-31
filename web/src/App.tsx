import { useEffect, useState } from "react";

import { connect } from "./api";
import { Dashboard } from "./pages/Dashboard";
import { History } from "./pages/History";
import { Profile } from "./pages/Profile";
import { Progress } from "./pages/Progress";

const PAGES = { dashboard: Dashboard, history: History, progress: Progress, profile: Profile };
type Page = keyof typeof PAGES;

export default function App() {
  const [page, setPage] = useState<Page>("dashboard");
  const [theme, setTheme] = useState("dark");
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    connect().then(
      () => setReady(true),
      (reason: Error) => setError(reason.message),
    );
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const Current = PAGES[page];
  return (
    <>
      <header className="topbar">
        <div className="topbar__inner">
          <strong>AI Calorie Tracker</strong>
          <nav>
            {(Object.keys(PAGES) as Page[]).map((key) => (
              <button type="button" key={key} aria-current={key === page ? "page" : undefined} onClick={() => setPage(key)}>
                {key[0].toUpperCase() + key.slice(1)}
              </button>
            ))}
          </nav>
          <button type="button" className="theme" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
            {theme === "dark" ? "Light" : "Dark"}
          </button>
        </div>
      </header>
      <main>
        <h1>{page[0].toUpperCase() + page.slice(1)}</h1>
        {error ? <p className="notice">{error}</p> : ready ? <Current /> : <p className="muted">Loading...</p>}
      </main>
    </>
  );
}
