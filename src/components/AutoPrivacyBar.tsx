import { ChevronDown } from "lucide-react";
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
    <section className="auto-scope">
      <label className="auto-check">
        <span>{zh ? "自动识别" : "Auto-detect"}</span>
        <input
          role="switch"
          type="checkbox"
          disabled={disabled}
          checked={enabled}
          onChange={(e) => onToggleEnabled(e.target.checked)}
        />
      </label>
      {enabled && (
        <>
          <div className="detect-grid">
            {PRIVACY_TYPES.map((type) => (
              <label key={type}>
                <input
                  type="checkbox"
                  disabled={disabled}
                  checked={selectedTypes.includes(type)}
                  onChange={() => onToggleType(type)}
                />
                {type === "phone" && zh
                  ? "手机和座机"
                  : typeLabel(type, locale)}
              </label>
            ))}
          </div>
          <details className="ignore-terms">
            <summary>
              <ChevronDown size={14} />
              {zh ? "自动识别时忽略的词" : "Terms to ignore"}
              {exempt > 0 ? " (" + exempt + ")" : ""}
            </summary>
            <textarea
              value={whitelistText}
              rows={2}
              onChange={(e) => onWhitelistChange(e.target.value)}
              disabled={disabled}
              placeholder={
                zh
                  ? "用逗号或换行分隔。手动规则仍会生效。"
                  : "Separate terms with commas or newlines."
              }
            />
          </details>
        </>
      )}
    </section>
  );
}
