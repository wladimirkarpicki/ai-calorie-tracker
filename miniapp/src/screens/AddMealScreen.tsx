/* Экран Добавления еды: текст, штрихкод, переход в чат для фото/голоса.
   Превью блюда перед записью (паттерн Fabrika, docs/13). */

import { useState } from "react";
import { Button } from "../components/controls";
import { Card } from "../components/data";
import { IconCamera } from "../components/icons";
import { translate, type Lang, type TKey } from "../i18n";
import { apiSaveBarcode, apiSaveText } from "../api";

interface DigestItem { name: string; grams: number; confidence: number; hidden: boolean }

interface Digest {
  dish: string;
  total_grams: number;
  confidence: number;
  items: DigestItem[];
  alcohol_grams: number;
  range_pct: number;
  portion_note: string;
}

export function AddMealScreen({ lang }: { lang: Lang }) {
  const t = (key: TKey) => translate(lang, key);
  const [mode, setMode] = useState<"text" | "barcode">("text");
  const [text, setText] = useState("");
  const [barcode, setBarcode] = useState("");
  const [digest, setDigest] = useState<Digest | null>(null);
  const [status, setStatus] = useState<"idle" | "loading" | "error" | "done">("idle");

  async function apiPost(path: string, body: unknown) {
    const res = await fetch(path, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Telegram-Init-Data": window.Telegram?.WebApp?.initData ?? "",
      },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  }

  async function parseText() {
    setStatus("loading");
    try {
      const data = await apiPost("/api/meals/text", { text });
      setDigest(data.digest);
      setStatus("idle");
    } catch {
      setStatus("error");
    }
  }

  async function saveText() {
    setStatus("loading");
    try {
      await apiSaveText(text);
      setStatus("done");
      setDigest(null);
      setText("");
    } catch {
      setStatus("error");
    }
  }

  async function saveBarcode() {
    setStatus("loading");
    try {
      await apiSaveBarcode(barcode, 100);
      setStatus("done");
      setBarcode("");
    } catch {
      setStatus("error");
    }
  }

  return (
    <div className="screen">
      <header className="screen__header">
        <h1 className="screen__title">{lang === "ru" ? "Добавить" : "Add meal"}</h1>
      </header>

      <div className="tabs" role="tablist" aria-label="meal source">
        <button type="button" role="tab" aria-selected={mode === "text"}
          className={`tabs__tab${mode === "text" ? " tabs__tab--selected" : ""}`}
          onClick={() => setMode("text")}>
          {lang === "ru" ? "Текст" : "Text"}
        </button>
        <button type="button" role="tab" aria-selected={mode === "barcode"}
          className={`tabs__tab${mode === "barcode" ? " tabs__tab--selected" : ""}`}
          onClick={() => setMode("barcode")}>
          {lang === "ru" ? "Штрихкод" : "Barcode"}
        </button>
      </div>

      {mode === "text" ? (
        <Card>
          <label className="row__label" htmlFor="meal-text">
            {lang === "ru" ? "Опиши, что съел" : "Describe what you ate"}
          </label>
          <textarea
            id="meal-text"
            className="input"
            rows={4}
            value={text}
            placeholder={lang === "ru"
              ? "плов 300 г, салат 150 г"
              : "pilaf 300 g, salad 150 g"}
            onChange={(e) => setText(e.target.value)}
          />
          <Button onClick={parseText} loading={status === "loading"}
                  disabled={text.trim().length < 3}>
            {lang === "ru" ? "Распознать" : "Parse"}
          </Button>
          {digest ? (
            <Button onClick={saveText} loading={status === "loading"}
                    full>
              {lang === "ru" ? "Записать приём" : "Save meal"}
            </Button>
          ) : null}
        </Card>
      ) : (
        <Card>
          <label className="row__label" htmlFor="barcode-input">
            {lang === "ru" ? "Цифры штрихкода" : "Barcode digits"}
          </label>
          <input
            id="barcode-input"
            className="input"
            inputMode="numeric"
            value={barcode}
            onChange={(e) => setBarcode(e.target.value.replace(/[^0-9]/g, ""))}
            placeholder="4600705570031"
          />
          <Button onClick={saveBarcode} loading={status === "loading"}
                  disabled={barcode.length < 8}>
            {lang === "ru" ? "Добавить 100 г" : "Add 100 g"}
          </Button>
        </Card>
      )}

      {status === "error" ? (
        <Card><p role="alert">{t("error_network")}</p></Card>
      ) : null}

      {status === "done" ? (
        <Card><p role="status">{lang === "ru" ? "Записано" : "Saved"}</p></Card>
      ) : null}

      {digest ? (
        <Card title={digest.dish}>
          <p className="screen__hint">
            {digest.total_grams} г, {lang === "ru" ? "оценка" : "estimate"}{" "}
            {digest.portion_note}
          </p>
          <ul className="empty__examples">
            {digest.items.map((item) => (
              <li key={item.name} className="empty__example">
                <span>{item.name}{item.hidden ? (lang === "ru" ? " (скрытое)" : " (hidden)") : ""}</span>
                <span>{item.grams} г</span>
              </li>
            ))}
          </ul>
          <p className="screen__hint">{t("disclaimer")}</p>
        </Card>
      ) : null}

      <Card>
        <h3 className="card__title">
          {lang === "ru" ? "Фото и голос" : "Photo and voice"}
        </h3>
        <p className="screen__hint">
          {lang === "ru"
            ? "Фото блюда и голосовые сообщения я разбираю в чате бота: отправь их туда."
            : "I parse food photos and voice messages in the bot chat: send them there."}
        </p>
        <Button variant="secondary" full>
          <IconCamera size={18} />
          {lang === "ru" ? "Открыть чат" : "Open chat"}
        </Button>
      </Card>
    </div>
  );
}
