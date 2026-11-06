/* Экран Рекомендации: дневные советы из BFF (/api/advice). */

import { useEffect, useState } from "react";
import { Card } from "../components/data";
import { translate, type Lang, type TKey } from "../i18n";
import { webApp } from "../telegram";

interface AdviceItem { code: string; text: string }

export function AdviceScreen({ lang }: { lang: Lang }) {
  const t = (key: TKey) => translate(lang, key);
  const title = translate(lang, "screen_advice");
  const [items, setItems] = useState<AdviceItem[]>([]);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    fetch("/api/advice", {
      headers: { "X-Telegram-Init-Data": webApp()?.initData ?? "" },
    })
      .then((r) => r.json())
      .then((data) => {
        if (alive) setItems(data.advice ?? []);
      })
      .catch(() => { if (alive) setError(true); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, []);

  return (
    <div className="screen">
      <header className="screen__header">
        <h1 className="screen__title">{title}</h1>
      </header>

      {loading ? <Card><p className="screen__hint">{t("loading")}</p></Card> : null}
      {error ? <Card><p role="alert">{t("error_network")}</p></Card> : null}

      {!loading && !error && items.length === 0 ? (
        <Card>
          <p className="screen__hint">
            {lang === "ru"
              ? "Пока нечего советовать: добавь приёмы пищи."
              : "Nothing to advise yet: log your meals."}
          </p>
        </Card>
      ) : null}

      {items.map((item) => (
        <Card key={item.code}>
          <p style={{ margin: 0 }}>{item.text}</p>
        </Card>
      ))}

      <p className="screen__hint">{t("disclaimer")}</p>
    </div>
  );
}
