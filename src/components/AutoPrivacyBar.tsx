import { useState } from "react";
import { ChevronDown, ChevronUp, ShieldCheck, Sparkles } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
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

const ENTITY_LABELS: Record<string, Record<PrivacyEntityType, string>> = {
  "zh-CN": {
    id_number: "6国证件号",
    phone: "手机号/电话",
    bank_card: "银行卡/IBAN",
    email: "邮箱",
    person: "姓名",
    org: "公司/机构",
    address: "地址",
    other: "其他（站点/点位/项目）",
  },
  en: {
    id_number: "ID / SSN / NIR",
    phone: "Phone",
    bank_card: "Card / IBAN",
    email: "Email",
    person: "Name",
    org: "Organization",
    address: "Address",
    other: "Other (Sites / Projects)",
  },
};

const ALL_TYPES: PrivacyEntityType[] = [
  "id_number",
  "phone",
  "bank_card",
  "email",
  "person",
  "org",
  "address",
  "other",
];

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
  const [showWhitelist, setShowWhitelist] = useState(false);
  const isZh = locale === "zh-CN";
  const labels = isZh ? ENTITY_LABELS["zh-CN"] : ENTITY_LABELS.en;

  return (
    <section className="rounded-2xl border border-indigo-200/80 bg-gradient-to-br from-indigo-50/60 via-white to-white p-5 shadow-xs dark:border-indigo-900/60 dark:from-indigo-950/30 dark:via-slate-900 dark:to-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex cursor-pointer items-center gap-2.5">
          <input
            type="checkbox"
            disabled={disabled}
            checked={enabled}
            onChange={(e) => onToggleEnabled(e.target.checked)}
            className="h-4 w-4 rounded border-indigo-300 text-indigo-600 focus:ring-indigo-500"
          />
          <span className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100">
            <Sparkles className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            {isZh
              ? "智能离线隐私识别（6国校验 + 万行大表格列画像）"
              : "Smart Offline Privacy Detection (6-Country Validators + Large Table Profiling)"}
          </span>
        </label>

        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
          <ShieldCheck className="h-3.5 w-3.5" />
          {isZh ? "100% 本地算法，绝不联网" : "100% Local · Zero Cloud AI"}
        </span>
      </div>

      {enabled && (
        <div className="mt-3.5 space-y-3">
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {isZh
              ? "自动同时识别中/美/日/韩/西/法 6 国证件（带 ISO/Luhn/Mod-97 校验防误报）、手机、银行卡、邮箱、机构及大表格敏感列，无需手动逐个填词。"
              : "Automatically detects validated IDs (CN/US/JP/KR/ES/FR), phones, Luhn cards/IBAN, emails, organizations, and sensitive Excel columns simultaneously across languages."}
          </p>

          <div className="flex flex-wrap gap-2">
            {ALL_TYPES.map((typeKey) => {
              const active = selectedTypes.includes(typeKey);
              return (
                <button
                  key={typeKey}
                  type="button"
                  disabled={disabled}
                  onClick={() => onToggleType(typeKey)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                    active
                      ? "border-indigo-500 bg-indigo-600 text-white shadow-2xs"
                      : "border-slate-200 bg-white text-slate-600 hover:border-indigo-300 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                  }`}
                >
                  {labels[typeKey]}
                </button>
              );
            })}
          </div>

          <div>
            <button
              type="button"
              onClick={() => setShowWhitelist((v) => !v)}
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
            >
              {showWhitelist ? (
                <ChevronUp className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
              {isZh
                ? "白名单配置（填入永不拦截的专有名词，选填）"
                : "Whitelist (terms never flagged, optional)"}
            </button>

            {showWhitelist && (
              <textarea
                rows={2}
                disabled={disabled}
                value={whitelistText}
                onChange={(e) => onWhitelistChange(e.target.value)}
                placeholder={
                  isZh
                    ? "用逗号或换行分隔，例如：示范模板有限公司, 公开测试账号"
                    : "Comma or newline separated, e.g.: Public Corp, Example LLC"
                }
                className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            )}
          </div>
        </div>
      )}
    </section>
  );
}
