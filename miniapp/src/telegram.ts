/* Telegram WebApp: доступ к initData, тема, mainButton, haptics. */

export interface TelegramWebApp {
  initData: string;
  initDataUnsafe: { user?: { id: number; language_code?: string } };
  colorScheme: "light" | "dark";
  themeParams: Record<string, string>;
  ready(): void;
  expand(): void;
  onEvent(event: string, handler: () => void): void;
  offEvent(event: string, handler: () => void): void;
  setHeaderColor(color: string): void;
  openTelegramLink(url: string): void;
  HapticFeedback?: { impactOccurred(style: string): void };
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

export function webApp(): TelegramWebApp | undefined {
  return window.Telegram?.WebApp;
}

export function initTelegram(): { lang: string; scheme: "light" | "dark" } {
  const app = webApp();
  if (!app) {
    return { lang: "ru", scheme: "light" };
  }
  app.ready();
  app.expand();
  return {
    lang: app.initDataUnsafe.user?.language_code ?? "ru",
    scheme: app.colorScheme === "dark" ? "dark" : "light",
  };
}

export function applyTheme(scheme: "light" | "dark"): void {
  document.documentElement.dataset.theme = scheme;
}
