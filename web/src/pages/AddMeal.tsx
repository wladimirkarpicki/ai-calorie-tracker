import { useState } from "react";

import { api, type Meal } from "../api";
import { Card, Segmented } from "../components/ui";

type Mode = "photo" | "text" | "barcode" | "repeat";

/* Downscale in the browser so the upload stays small. */
async function toJpegBase64(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.85).split(",")[1];
}

export function AddMeal({
  recognition,
  recent,
  onAdded,
}: {
  recognition: boolean;
  recent: Meal[];
  onAdded: () => void;
}) {
  const [mode, setMode] = useState<Mode>(recognition ? "photo" : "barcode");
  const [text, setText] = useState("");
  const [barcode, setBarcode] = useState("");
  const [grams, setGrams] = useState("100");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setStatus("Working...");
    try {
      setStatus(await action());
      onAdded();
    } catch (error) {
      setStatus((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const needsKey = !recognition && (mode === "photo" || mode === "text");

  return (
    <Card title="Add a meal" note="Photo and text are estimated by the vision model; barcodes use Open Food Facts.">
      <Segmented<Mode>
        value={mode}
        onChange={(next) => {
          setMode(next);
          setStatus("");
        }}
        options={[
          ["photo", "Photo"],
          ["text", "Text"],
          ["barcode", "Barcode"],
          ["repeat", "Repeat"],
        ]}
      />
      {needsKey ? (
        <p className="notice">
          Recognition is off: the server has no Google AI Studio key (GOOGLE_AI_STUDIO_KEY).
        </p>
      ) : null}
      {mode === "photo" ? (
        <label className={`drop${needsKey || busy ? " drop--off" : ""}`}>
          Choose a photo of your plate
          <input
            type="file"
            accept="image/*"
            disabled={needsKey || busy}
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (file) {
                void run(async () => `Added: ${(await api.savePhoto(await toJpegBase64(file))).digest.dish}`);
              }
            }}
          />
        </label>
      ) : null}
      {mode === "text" ? (
        <form
          className="row"
          onSubmit={(event) => {
            event.preventDefault();
            void run(async () => `Added: ${(await api.saveText(text)).dish}`);
          }}
        >
          <input
            className="grow"
            aria-label="Describe the meal"
            placeholder="Two eggs, toast with butter, a coffee"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button className="primary" disabled={needsKey || busy || !text.trim()}>Add</button>
        </form>
      ) : null}
      {mode === "barcode" ? (
        <form
          className="row"
          onSubmit={(event) => {
            event.preventDefault();
            void run(async () => `Added: ${(await api.saveBarcode(barcode, Number(grams) || 100)).name}`);
          }}
        >
          <input
            className="grow"
            aria-label="Barcode"
            inputMode="numeric"
            placeholder="Barcode, for example 3017620422003"
            value={barcode}
            onChange={(e) => setBarcode(e.target.value)}
          />
          <input aria-label="Grams" type="number" min={1} value={grams} onChange={(e) => setGrams(e.target.value)} />
          <button className="primary" disabled={busy || barcode.trim().length < 8}>Add</button>
        </form>
      ) : null}
      {mode === "repeat" ? (
        <ul className="list">
          {recent.map((meal) => (
            <li key={meal.id}>
              <span>{meal.dish}</span>
              <span className="muted">{Math.round((meal.kcal_min + meal.kcal_max) / 2)} kcal</span>
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(async () => {
                  await api.repeat(meal.id);
                  return `Added: ${meal.dish}`;
                })}
              >
                Add again
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="status" role="status">{status}</p>
    </Card>
  );
}
