import { useState } from "react";
import {
  Clock,
  FolderCog,
  Globe,
  Info,
  Monitor,
  Moon,
  RotateCcw,
  Sliders,
  Sun,
} from "lucide-react";
import {
  useSettings,
  type ThemeMode,
} from "../contexts/SettingsContext";
import pkg from "../../package.json";
import {
  LOCALE_OPTIONS,
  formatMsg,
  type LanguagePreference,
} from "../i18n/translations";

export function SettingsPanel() {
  const { settings, t, updateSettings, resetSettings } = useSettings();
  const [resetNotice, setResetNotice] = useState(false);

  const themeOptions: Array<{
    value: ThemeMode;
    label: string;
    icon: React.ReactNode;
  }> = [
    { value: "system", label: t.themeSystem, icon: <Monitor className="h-4 w-4" /> },
    { value: "auto", label: t.themeAuto, icon: <Clock className="h-4 w-4" /> },
    { value: "light", label: t.themeLight, icon: <Sun className="h-4 w-4" /> },
    { value: "dark", label: t.themeDark, icon: <Moon className="h-4 w-4" /> },
  ];

  const handleReset = () => {
    resetSettings();
    setResetNotice(true);
    window.setTimeout(() => setResetNotice(false), 2500);
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
          {t.settingsTitle}
        </h2>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          {t.settingsSubtitle}
        </p>
      </div>

      {/* 1. Language & Appearance */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-100">
          <Globe className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {t.appearanceSection}
        </h3>

        <div className="space-y-5">
          {/* Language */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-xs font-medium text-slate-800 dark:text-slate-200">
                {t.languageLabel}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                {t.languageDesc}
              </div>
            </div>
            <select
              value={settings.language}
              onChange={(e) =>
                updateSettings({
                  language: e.target.value as LanguagePreference,
                })
              }
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            >
              {LOCALE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.value === "auto" ? t.languageAutoLabel : opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Theme */}
          <div className="border-t border-slate-100 pt-4 dark:border-slate-800">
            <div className="mb-2">
              <div className="text-xs font-medium text-slate-800 dark:text-slate-200">
                {t.themeLabel}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                {t.themeDesc}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              {themeOptions.map((item) => {
                const active = settings.theme === item.value;
                return (
                  <button
                    key={item.value}
                    type="button"
                    onClick={() => updateSettings({ theme: item.value })}
                    className={`flex items-center justify-center gap-2 rounded-xl border px-3 py-2.5 text-xs font-medium transition ${
                      active
                        ? "border-indigo-500 bg-indigo-50 text-indigo-700 shadow-2xs dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-300"
                        : "border-slate-200 bg-slate-50/70 text-slate-700 hover:border-indigo-300 dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-300 dark:hover:border-indigo-500"
                    }`}
                  >
                    {item.icon}
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
            {settings.theme === "auto" && (
              <p className="mt-2 text-[11px] text-indigo-600 dark:text-indigo-400">
                {t.themeAutoHint}
              </p>
            )}
          </div>
        </div>
      </section>

      {/* 2. Output & Workflow */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-100">
          <FolderCog className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {t.workflowSection}
        </h3>

        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                {t.outputSuffixLabel}
              </label>
              <input
                type="text"
                value={settings.defaultOutputSuffix}
                onChange={(e) =>
                  updateSettings({ defaultOutputSuffix: e.target.value })
                }
                placeholder="_masked"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
              <p className="mt-1 text-[11px] text-slate-400 dark:text-slate-500">
                {t.outputSuffixDesc}
              </p>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                {t.anonFilePrefixLabel}
              </label>
              <input
                type="text"
                value={settings.anonymousFilePrefix}
                onChange={(e) =>
                  updateSettings({ anonymousFilePrefix: e.target.value })
                }
                placeholder="File_"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                {t.anonDirPrefixLabel}
              </label>
              <input
                type="text"
                value={settings.anonymousDirPrefix}
                onChange={(e) =>
                  updateSettings({ anonymousDirPrefix: e.target.value })
                }
                placeholder="Dir_"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
          </div>

          <div className="space-y-3 border-t border-slate-100 pt-4 dark:border-slate-800">
            <label className="flex cursor-pointer items-start justify-between gap-4">
              <div>
                <div className="text-xs font-medium text-slate-800 dark:text-slate-200">
                  {t.autoOpenOutputLabel}
                </div>
                <div className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                  {t.autoOpenOutputDesc}
                </div>
              </div>
              <input
                type="checkbox"
                checked={settings.autoOpenOutput}
                onChange={(e) =>
                  updateSettings({ autoOpenOutput: e.target.checked })
                }
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600 dark:border-slate-600"
              />
            </label>

            <label className="flex cursor-pointer items-start justify-between gap-4">
              <div>
                <div className="text-xs font-medium text-slate-800 dark:text-slate-200">
                  {t.rememberRulesLabel}
                </div>
                <div className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                  {t.rememberRulesDesc}
                </div>
              </div>
              <input
                type="checkbox"
                checked={settings.rememberRules}
                onChange={(e) =>
                  updateSettings({ rememberRules: e.target.checked })
                }
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600 dark:border-slate-600"
              />
            </label>
          </div>
        </div>
      </section>

      {/* 3. Advanced Engine Parameters */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-100">
          <Sliders className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {t.advancedSection}
        </h3>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              {t.scannedPdfThresholdLabel}
            </label>
            <input
              type="number"
              min={0}
              max={500}
              value={settings.scannedPdfMinChars}
              onChange={(e) =>
                updateSettings({
                  scannedPdfMinChars: Math.max(0, Number(e.target.value) || 0),
                })
              }
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
            <p className="mt-1 text-[11px] text-slate-400 dark:text-slate-500">
              {t.scannedPdfThresholdDesc}
            </p>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              {t.pdfFallbackLabel}
            </label>
            <input
              type="text"
              value={settings.pdfRedactFallback}
              onChange={(e) =>
                updateSettings({ pdfRedactFallback: e.target.value })
              }
              placeholder="***"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
            <p className="mt-1 text-[11px] text-slate-400 dark:text-slate-500">
              {t.pdfFallbackDesc}
            </p>
          </div>
        </div>
      </section>

      {/* 4. About & Reset */}
      <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-2.5 text-xs text-slate-600 dark:text-slate-400">
          <Info className="h-4 w-4 text-indigo-500" />
          <div>
            <div className="font-semibold text-slate-800 dark:text-slate-200">
              {t.aboutSection}
            </div>
            <div className="mt-0.5 text-[11px]">
              {formatMsg(t.aboutOfflineNote, { version: pkg.version })}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {resetNotice && (
            <span className="text-xs font-medium text-emerald-600 dark:text-emerald-400">
              {t.resetDoneToast}
            </span>
          )}
          <button
            type="button"
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            {t.resetDefaultsBtn}
          </button>
        </div>
      </section>
    </div>
  );
}
