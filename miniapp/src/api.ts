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
