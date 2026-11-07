/* Клиент BFF (docs/06): initData передаётся заголовком на каждый запрос. */

import { webApp } from "./telegram";

const BASE = "";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const app = webApp();
  const response = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-Telegram-Init-Data": app?.initData ?? "",
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(`api ${response.status}: ${detail}`);
  }
  return (await response.json()) as T;
}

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
  status: string;
}

export interface TodayPayload {
  norm_kcal: number;
  eaten: number;
  left: number;
  protein_g: number;
  fat_g: number;
  carbs_g: number;
  quota: { used: number; limit: number; tariff: string };
  meals: Meal[];
}

export interface StatsPayload {
  period: "day" | "week" | "month";
  avg_kcal: number;
  days_in_goal: number;
  streak: number;
  bars: { day: string; kcal: number }[];
  norm_kcal: number;
}

export interface ProfilePayload {
  norm_kcal: number;
  goal: string;
  activity: string;
  weight_kg: number | null;
  lang: string;
  tariff: string;
}

export function apiToday(): Promise<TodayPayload> {
  return call<TodayPayload>("/api/today");
}

export function apiStats(period: string): Promise<StatsPayload> {
  return call<StatsPayload>(`/api/stats?period=${period}`);
}

export function apiProfile(): Promise<ProfilePayload> {
  return call<ProfilePayload>("/api/profile");
}

export function apiUpdateProfile(payload: Record<string, unknown>): Promise<ProfilePayload> {
  return call<ProfilePayload>("/api/profile", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface TonInvoice {
  reference: string;
  memo: string;
  master: string;
  wallet: string;
  amount_usd: string;
  amount_units: number;
  decimals: number;
  jetton_gas: number;
  expires_in: number;
}

export function apiCreateTonInvoice(plan: "pro_month" | "pro_year"): Promise<TonInvoice> {
  return call<TonInvoice>("/api/payments/ton", {
    method: "POST",
    body: JSON.stringify({ plan }),
  });
}

export function apiVerifyTonInvoice(reference: string): Promise<{ outcome: string }> {
  return call<{ outcome: string }>("/api/payments/ton/verify", {
    method: "POST",
    body: JSON.stringify({ reference }),
  });
}

export interface WeeklyPayload {
  avg_kcal: number;
  norm_kcal: number;
  days_full: number;
  days_total: number;
  days_in_goal: number;
  avg_protein_g: number;
  protein_goal_g: number;
  best_streak: number;
  tasks: { code: string; text: string }[];
  disclaimer: string;
}

export interface WeightTrendPayload {
  points: number;
  last_kg: number | null;
  trend: {
    weekly_change_pct: number;
    weekly_change_kg: number;
    weeks_off_target: number;
    direction: string;
  };
  adjustment: { apply: boolean; factor: number; reason: string };
  advice: { code: string; text: string }[];
  disclaimer: string;
}

export function apiWeekly(): Promise<WeeklyPayload> {
  return call<WeeklyPayload>("/api/weekly");
}

export function apiWeightTrend(): Promise<WeightTrendPayload> {
  return call<WeightTrendPayload>("/api/weight/trend");
}

export function apiAddWeight(kg: number): Promise<WeightTrendPayload> {
  return call<WeightTrendPayload>("/api/weight", {
    method: "POST",
    body: JSON.stringify({ kg }),
  });
}

export function apiSaveText(text: string): Promise<{ meal_id: number; dish: string }> {
  return call<{ meal_id: number; dish: string }>("/api/meals/text/save", {
    method: "POST",
    body: JSON.stringify({ text }),
  });
}

export function apiSaveBarcode(barcode: string, grams = 100) {
  return call<{ meal_id: number; name: string; grams: number; source: string }>(
    "/api/meals/barcode/save",
    { method: "POST", body: JSON.stringify({ barcode, grams }) },
  );
}
