import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import {
  TRANSLATIONS,
  resolveLocale,
  type LanguagePreference,
  type Messages,
  type SupportedLocale,
} from "../i18n/translations";

export type ThemeMode = "system" | "auto" | "light" | "dark";

export interface AppSettings {
  language: LanguagePreference;
  theme: ThemeMode;
  defaultOutputSuffix: string;
  anonymousFilePrefix: string;
  anonymousDirPrefix: string;
  autoOpenOutput: boolean;
  rememberRules: boolean;
  scannedPdfMinChars: number;
  pdfRedactFallback: string;
}

export const DEFAULT_SETTINGS: AppSettings = {
  language: "auto",
  theme: "system",
  defaultOutputSuffix: "_masked",
  anonymousFilePrefix: "File_",
  anonymousDirPrefix: "Dir_",
  autoOpenOutput: false,
  rememberRules: true,
  scannedPdfMinChars: 20,
  pdfRedactFallback: "***",
};

const STORAGE_KEY = "folder-cloak-settings-v1";

function loadInitialSettings(): AppSettings {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULT_SETTINGS;
    const parsed = JSON.parse(raw) as Partial<AppSettings>;
    return {
      ...DEFAULT_SETTINGS,
      ...parsed,
    };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

function computeIsDark(mode: ThemeMode, systemPrefersDark: boolean): boolean {
  if (mode === "dark") return true;
  if (mode === "light") return false;
  if (mode === "auto") {
    const hour = new Date().getHours();
    return hour < 7 || hour >= 19;
  }
  return systemPrefersDark;
}

interface SettingsContextValue {
  settings: AppSettings;
  locale: SupportedLocale;
  t: Messages;
  isDark: boolean;
  updateSettings: (patch: Partial<AppSettings>) => void;
  resetSettings: () => void;
}

const SettingsContext = createContext<SettingsContextValue | null>(null);

export function SettingsProvider({ children }: { children: React.ReactNode }) {
  const [settings, setSettings] = useState<AppSettings>(loadInitialSettings);
  const [systemDark, setSystemDark] = useState<boolean>(() =>
    typeof window !== "undefined" && window.matchMedia
      ? window.matchMedia("(prefers-color-scheme: dark)").matches
      : false,
  );
  const [, setTimeTick] = useState(0);

  // Listen to OS dark/light mode changes
  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    mq.addEventListener("change", listener);
    return () => mq.removeEventListener("change", listener);
  }, []);

  // Re-evaluate time-based auto theme every 60 seconds
  useEffect(() => {
    if (settings.theme !== "auto") return;
    const id = window.setInterval(() => setTimeTick((n) => n + 1), 60_000);
    return () => window.clearInterval(id);
  }, [settings.theme]);

  const isDark = computeIsDark(settings.theme, systemDark);
  const locale = useMemo(
    () => resolveLocale(settings.language),
    [settings.language],
  );
  const t = TRANSLATIONS[locale];

  // Apply .dark class, <html lang="...">, and sync native macOS/Windows menu bar language
  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", isDark);
    root.lang = locale;
    import("../lib/sidecar")
      .then((m) => m.syncNativeMenuLanguage(locale))
      .catch(() => {});
  }, [isDark, locale]);

  // Persist settings to localStorage
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
    } catch {
      // Ignore storage quota errors
    }
  }, [settings]);

  const updateSettings = (patch: Partial<AppSettings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
  };

  const resetSettings = () => {
    setSettings(DEFAULT_SETTINGS);
  };

  return (
    <SettingsContext.Provider
      value={{ settings, locale, t, isDark, updateSettings, resetSettings }}
    >
      {children}
    </SettingsContext.Provider>
  );
}

export function useSettings(): SettingsContextValue {
  const ctx = useContext(SettingsContext);
  if (!ctx) {
    throw new Error("useSettings must be used inside SettingsProvider");
  }
  return ctx;
}
