import { Check, ChevronDown, ScanSearch } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import { PRIVACY_TYPES, typeLabel } from "../lib/privacy";
import type { PrivacyEntityType } from "../types/engine";

interface AutoPrivacyBarProps {
  enabled: boolean;
  selectedTypes: PrivacyEntityType[];
  whitelistText: string;
  disabled?: boolean;
  onToggleEnabled: (v: boolean) => void;
  onToggleType: (t: PrivacyEntityType) => void;
  onWhitelistChange: (text: string) => void;
}

export function AutoPrivacyBar({
  enabled,
  selectedTypes,
  whitelistText,
  disabled,
  onToggleEnabled,
  onToggleType,
  onWhitelistChange,
}: AutoPrivacyBarProps) {
  const { locale } = useSettings();
  const zh = locale === "zh-CN";
  const exempt = whitelistText
    .split(/[\n,，;；]+/)
    .filter((s) => s.trim()).length;
  return (
    <section className="rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <ScanSearch className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {zh ? "自动识别范围" : "Detection scope"}
        </h2>
        <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
          <input
            type="checkbox"
            disabled={disabled}
            checked={enabled}
            onChange={(e) => onToggleEnabled(e.target.checked)}
          />
          {zh ? "在本机自动识别" : "Detect on this device"}
        </label>
      </div>
      {enabled && (
        <>
          <div className="my-3 flex flex-wrap gap-2">
            {PRIVACY_TYPES.map((type) => {
              const active = selectedTypes.includes(type);
              return (
                <button
                  key={type}
                  type="button"
                  aria-pressed={active}
                  disabled={disabled}
                  onClick={() => onToggleType(type)}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                    active
                      ? "border-indigo-200 bg-indigo-50 text-indigo-800 hover:border-indigo-400 dark:border-indigo-700 dark:bg-indigo-950 dark:text-indigo-200"
                      : "border-slate-200 text-slate-600 hover:border-indigo-300 dark:border-slate-700 dark:text-slate-300"
                  }`}
                >
                  <span
                    className={`flex h-3.5 w-3.5 items-center justify-center rounded border ${
                      active
                        ? "border-indigo-600 bg-indigo-600 text-white dark:border-indigo-400 dark:bg-indigo-500"
                        : "border-slate-300 dark:border-slate-500"
                    }`}
                  >
                    {active && <Check className="h-3 w-3" strokeWidth={3} />}
                  </span>
                  {typeLabel(type, locale)}
                </button>
              );
            })}
          </div>
          <details className="group text-xs">
            <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-slate-600 hover:text-indigo-700 dark:text-slate-300 dark:hover:text-indigo-300">
              <ChevronDown className="h-3.5 w-3.5 -rotate-90 group-open:rotate-0" />
              {zh ? "自动识别时忽略的词" : "Ignore during detection"}
              {exempt > 0 && ` (${exempt})`}
            </summary>
            <textarea
              rows={2}
              disabled={disabled}
              value={whitelistText}
              onChange={(e) => onWhitelistChange(e.target.value)}
              placeholder={
                zh
                  ? "用逗号或换行分隔。手动添加的规则仍会生效。"
                  : "Separate with commas or newlines. Manual rules still apply."
              }
              className="mt-2 block w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 dark:border-slate-600"
            />
          </details>
        </>
      )}
    </section>
  );
}
