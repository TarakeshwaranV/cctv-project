export type ThemeMode = "dark" | "light";
export type DensityMode = "compact" | "comfortable";

export interface AppSettings {
  theme: ThemeMode;
  density: DensityMode;
  apiBaseUrl: string;
  wsUrl: string;
  cpiWarn: number;
  cpiHigh: number;
  cpiCritical: number;
  autoDismissToasts: boolean;
  showSpilloverMap: boolean;
}

const STORAGE_KEY = "sentinel_ui_settings_v2";

export const DEFAULT_SETTINGS: AppSettings = {
  theme: "dark",
  density: "compact",
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, ""),
  wsUrl:
    import.meta.env.VITE_WS_URL ||
    (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000")
      .replace(/\/$/, "")
      .replace(/^http/, "ws") + "/ws/events",
  cpiWarn: 40,
  cpiHigh: 70,
  cpiCritical: 85,
  autoDismissToasts: true,
  showSpilloverMap: true,
};

export function loadSettings(): AppSettings {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_SETTINGS;
    const parsed = JSON.parse(raw) as Partial<AppSettings>;
    return {
      ...DEFAULT_SETTINGS,
      ...parsed,
      apiBaseUrl: (parsed.apiBaseUrl || DEFAULT_SETTINGS.apiBaseUrl).replace(/\/$/, ""),
      cpiWarn: Math.max(10, Math.min(60, Number(parsed.cpiWarn ?? DEFAULT_SETTINGS.cpiWarn))),
      cpiHigh: Math.max(40, Math.min(85, Number(parsed.cpiHigh ?? DEFAULT_SETTINGS.cpiHigh))),
      cpiCritical: Math.max(
        60,
        Math.min(99, Number(parsed.cpiCritical ?? DEFAULT_SETTINGS.cpiCritical))
      ),
    };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export function saveSettings(next: AppSettings): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
}

export function applyTheme(theme: ThemeMode): void {
  document.documentElement.setAttribute("data-theme", theme);
}
