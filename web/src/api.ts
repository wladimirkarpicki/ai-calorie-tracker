/* Client for the CalSnap BFF (backend/src/calsnap/api/bff.py). Every number on
   screen comes from the server; nothing is computed from canned data here. */

export interface Meal {
  id: number;
  dish: string;
  kcal_min: number;
  kcal_max: number;
  grams: number;
  protein_g: number;
  fat_g: number;
  carbs_g: number;
  eaten_at: string;
  source: string;
}

export interface Today {
  norm_kcal: number;
  eaten: number;
  left: number;
  protein_g: number;
  fat_g: number;
  carbs_g: number;
  quota: { used: number; limit: number; tariff: string };
  meals: Meal[];
}

export interface Stats {
  avg_kcal: number;
  days_in_goal: number;
  streak: number;
  norm_kcal: number;
  bars: { day: string; kcal: number }[];
  top: { dish: string; times: number; kcal: number }[];
}

export interface Weekly {
  norm_kcal: number;
  avg_kcal: number;
  days_full: number;
  days_total: number;
  days_in_goal: number;
  avg_protein_g: number;
  protein_goal_g: number;
  tasks: { code: string; text: string }[];
  disclaimer: string;
}

export interface WeightTrend {
  last_kg: number | null;
  trend: { weekly_change_kg: number; direction: string };
  adjustment: { reason: string };
  advice: { code: string; text: string }[];
  disclaimer: string;
}

export interface Advice {
  advice: { code: string; text: string }[];
}

export interface ExportData {
  profile: {
    sex: string | null;
    birth_year: number | null;
    height_cm: number | null;
    weight_kg: number | null;
    activity: string | null;
    goal: string | null;
    norm_kcal: number | null;
    tariff: string;
  };
  meals: {
    id: number;
    eaten_at_utc: string;
    source: string;
    kcal_min: number;
    kcal_max: number;
    protein_g: number | string;
    fat_g: number | string;
    carbs_g: number | string;
    items: { dish: string; grams: number | string; hidden: boolean }[];
  }[];
  weights: { day: string; kg: number | string }[];
}

let initData = "";

/* Inside Telegram the signed initData arrives in the URL hash. In a plain
   browser only the demo server (calsnap.api.demo) can issue a session. */
export async function connect(): Promise<void> {
  const fromTelegram = new URLSearchParams(location.hash.slice(1)).get("tgWebAppData");
  if (fromTelegram) {
    initData = fromTelegram;
    return;
  }
  const response = await fetch("/api/demo/session");
  if (!response.ok) throw new Error("Open this dashboard from the Telegram bot.");
  initData = ((await response.json()) as { init_data: string }).init_data;
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", "X-Telegram-Init-Data": initData },
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    const detail = typeof body?.detail === "string" ? body.detail : `HTTP ${response.status}`;
    throw new Error(detail);
  }
  return response;
}

const get = async <T,>(path: string): Promise<T> => (await request(path)).json() as Promise<T>;
const post = async <T,>(path: string, body: unknown): Promise<T> =>
  (await request(path, { method: "POST", body: JSON.stringify(body) })).json() as Promise<T>;

export const api = {
  features: () => get<{ recognition: boolean }>("/api/features"),
  today: () => get<Today>("/api/today"),
  stats: (period: "week" | "month") => get<Stats>(`/api/stats?period=${period}`),
  weekly: () => get<Weekly>("/api/weekly"),
  advice: () => get<Advice>("/api/advice"),
  weightTrend: () => get<WeightTrend>("/api/weight/trend"),
  exportData: () => get<ExportData>("/api/export?fmt=json"),
  exportCsv: async () => (await request("/api/export?fmt=csv")).blob(),
  addWeight: (kg: number) => post<WeightTrend>("/api/weight", { kg }),
  saveProfile: (payload: Record<string, unknown>) => post<unknown>("/api/profile", payload),
  saveText: (text: string) => post<{ dish: string }>("/api/meals/text/save", { text }),
  saveBarcode: (barcode: string, grams: number) =>
    post<{ name: string }>("/api/meals/barcode/save", { barcode, grams }),
  savePhoto: (image_b64: string) =>
    post<{ digest: { dish: string } }>("/api/meals/photo", { image_b64 }),
  repeat: (meal_id: number) => post<unknown>("/api/meals/repeat", { meal_id }),
  remove: async (mealId: number) => {
    await request(`/api/meals/${mealId}`, { method: "DELETE" });
  },
};

/* SQLite drops the offset, Postgres keeps it: both are UTC. */
export function parseUtc(stamp: string): Date {
  const iso = stamp.replace(" ", "T");
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
}
