import { useMemo, useState } from "react";
import { RotateCcw, Search, Sparkles, X } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import type { DetectedEntityItem, PrivacyEntityType } from "../types/engine";
import { makeEntityKey } from "./SmartPreviewPanel";

interface ExtractedEntitiesModalProps {
  open: boolean;
  detectedEntities: DetectedEntityItem[];
  selectedEntityKeys: Set<string>;
  customEntityMasks: Record<string, string>;
  disabled?: boolean;
  onClose: () => void;
  onToggleEntity: (key: string) => void;
  onToggleEntityGroup: (entityType: PrivacyEntityType, selectAll: boolean) => void;
  onChangeEntityMask: (key: string, mask: string) => void;
  onResetEntityMask: (key: string) => void;
}

const CATEGORY_ORDER: PrivacyEntityType[] = [
  "org",
  "person",
  "id_number",
  "phone",
  "email",
  "bank_card",
  "address",
  "other",
];

const CATEGORY_META: Record<
  PrivacyEntityType,
  { zh: string; en: string; badgeClass: string }
> = {
  org: {
    zh: "公司 / 机构",
    en: "Organizations",
    badgeClass:
      "bg-violet-100 text-violet-700 dark:bg-violet-950/70 dark:text-violet-300",
  },
  person: {
    zh: "姓名",
    en: "Names",
    badgeClass:
      "bg-sky-100 text-sky-700 dark:bg-sky-950/70 dark:text-sky-300",
  },
  id_number: {
    zh: "证件号",
    en: "IDs",
    badgeClass:
      "bg-rose-100 text-rose-700 dark:bg-rose-950/70 dark:text-rose-300",
  },
  phone: {
    zh: "手机号 / 电话",
    en: "Phones",
    badgeClass:
      "bg-amber-100 text-amber-700 dark:bg-amber-950/70 dark:text-amber-300",
  },
  email: {
    zh: "邮箱",
    en: "Emails",
    badgeClass:
      "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300",
  },
  bank_card: {
    zh: "银行卡 / IBAN",
    en: "Bank Cards",
    badgeClass:
      "bg-orange-100 text-orange-700 dark:bg-orange-950/70 dark:text-orange-300",
  },
  address: {
    zh: "地址",
    en: "Addresses",
    badgeClass:
      "bg-teal-100 text-teal-700 dark:bg-teal-950/70 dark:text-teal-300",
  },
  other: {
    zh: "其他（站点/点位/项目·默认不勾选）",
    en: "Other (Sites / Projects · Opt-in)",
    badgeClass:
      "bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200",
  },
};

export function ExtractedEntitiesModal({
  open,
  detectedEntities,
  selectedEntityKeys,
  customEntityMasks,
  disabled,
  onClose,
  onToggleEntity,
  onToggleEntityGroup,
  onChangeEntityMask,
  onResetEntityMask,
}: ExtractedEntitiesModalProps) {
  const { locale } = useSettings();
  const isZh = locale === "zh-CN";

  const [activeCategory, setActiveCategory] = useState<
    PrivacyEntityType | "all"
  >("all");
  const [query, setQuery] = useState("");

  const groupedAll = useMemo(() => {
    const map: Partial<Record<PrivacyEntityType, DetectedEntityItem[]>> = {};
    for (const ent of detectedEntities) {
      if (!map[ent.entity_type]) map[ent.entity_type] = [];
      map[ent.entity_type]!.push(ent);
    }
    return map;
  }, [detectedEntities]);

  const presentCategories = useMemo(
    () => CATEGORY_ORDER.filter((cat) => (groupedAll[cat]?.length ?? 0) > 0),
    [groupedAll],
  );

  const visibleGroups = useMemo(() => {
    const q = query.trim().toLowerCase();
    const cats =
      activeCategory === "all" ? presentCategories : [activeCategory];
    return cats
      .map((cat) => {
        const items = (groupedAll[cat] ?? []).filter((ent) => {
          if (!q) return true;
          const eKey = makeEntityKey(ent);
          const mask = customEntityMasks[eKey] ?? ent.suggested_mask;
          return (
            ent.value.toLowerCase().includes(q) ||
            mask.toLowerCase().includes(q)
          );
        });
        return { category: cat, items };
      })
      .filter((g) => g.items.length > 0);
  }, [activeCategory, customEntityMasks, groupedAll, presentCategories, query]);

  if (!open) return null;

  const selectedCount = detectedEntities.filter((e) =>
    selectedEntityKeys.has(makeEntityKey(e)),
  ).length;
  const customizedCount = Object.keys(customEntityMasks).length;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="flex max-h-[86vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900 dark:text-slate-100">
              <Sparkles className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              {isZh
                ? "自动提取词分类一览与自定义替换"
                : "Auto-Extracted Terms & Custom Replacements"}
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              {isZh
                ? "按类别查看所有自动识别出的词，勾选需要脱敏的项，并可直接为任意词输入专属替换词。"
                : "Browse all auto-detected terms by category, toggle items on/off, and customize the replacement for any term."}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Search & Category Tabs */}
        <div className="space-y-3 border-b border-slate-200 bg-slate-50/70 px-6 py-3.5 dark:border-slate-800 dark:bg-slate-950/40">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={
                isZh
                  ? "搜索提取的原词或替换词..."
                  : "Search extracted terms or replacements..."
              }
              className="w-full rounded-xl border border-slate-200 bg-white py-2 pr-3 pl-9 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            />
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => setActiveCategory("all")}
              className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                activeCategory === "all"
                  ? "bg-indigo-600 text-white shadow-2xs"
                  : "border border-slate-200 bg-white text-slate-600 hover:border-indigo-300 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
              }`}
            >
              {isZh
                ? `全部分类 (${detectedEntities.length})`
                : `All (${detectedEntities.length})`}
            </button>
            {presentCategories.map((cat) => {
              const count = groupedAll[cat]?.length ?? 0;
              const active = activeCategory === cat;
              return (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setActiveCategory(cat)}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                    active
                      ? "bg-indigo-600 text-white shadow-2xs"
                      : "border border-slate-200 bg-white text-slate-600 hover:border-indigo-300 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
                  }`}
                >
                  {isZh ? CATEGORY_META[cat].zh : CATEGORY_META[cat].en} ({count})
                </button>
              );
            })}
          </div>
        </div>

        {/* Categorized List */}
        <div className="flex-1 space-y-4 overflow-y-auto px-6 py-4">
          {detectedEntities.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-200 px-6 py-12 text-center text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
              {isZh
                ? "暂未自动提取到隐私词（请确认已开启智能识别并选择包含文本/文档的目录后扫描）。"
                : "No auto-detected terms yet. Make sure Smart Detection is enabled and scan a folder."}
            </div>
          ) : visibleGroups.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-200 px-6 py-10 text-center text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
              {isZh ? "没有匹配的提取词。" : "No matching terms."}
            </div>
          ) : (
            visibleGroups.map(({ category, items }) => {
              const meta = CATEGORY_META[category];
              const allChecked = items.every((it) =>
                selectedEntityKeys.has(makeEntityKey(it)),
              );
              return (
                <div
                  key={category}
                  className="overflow-hidden rounded-xl border border-slate-200 dark:border-slate-800"
                >
                  <div className="flex items-center justify-between bg-slate-50 px-4 py-2.5 dark:bg-slate-800/70">
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${meta.badgeClass}`}
                      >
                        {isZh ? meta.zh : meta.en}
                      </span>
                      <span className="text-xs text-slate-500 dark:text-slate-400">
                        {isZh ? `共 ${items.length} 项` : `${items.length} items`}
                      </span>
                    </div>
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() => onToggleEntityGroup(category, !allChecked)}
                      className="text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                    >
                      {allChecked
                        ? isZh
                          ? "取消本类全选"
                          : "Unselect all"
                        : isZh
                          ? "全选本类"
                          : "Select all"}
                    </button>
                  </div>

                  <div className="divide-y divide-slate-100 dark:divide-slate-800">
                    {items.map((ent) => {
                      const eKey = makeEntityKey(ent);
                      const checked = selectedEntityKeys.has(eKey);
                      const isCustom = customEntityMasks[eKey] !== undefined;
                      const currentMask = isCustom
                        ? customEntityMasks[eKey]
                        : ent.suggested_mask;

                      return (
                        <div
                          key={eKey}
                          className={`flex flex-wrap items-center gap-3 px-4 py-2.5 text-xs transition ${
                            checked
                              ? "bg-white dark:bg-slate-900"
                              : "bg-slate-50/70 opacity-60 dark:bg-slate-950/40"
                          }`}
                        >
                          <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2.5">
                            <input
                              type="checkbox"
                              disabled={disabled}
                              checked={checked}
                              onChange={() => onToggleEntity(eKey)}
                              className="h-3.5 w-3.5 shrink-0 rounded border-slate-300 text-indigo-600"
                            />
                            <span
                              className={`truncate font-mono font-medium ${
                                checked
                                  ? "text-slate-900 dark:text-slate-100"
                                  : "text-slate-400 line-through"
                              }`}
                              title={ent.value}
                            >
                              {ent.value}
                            </span>
                            <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500 dark:bg-slate-800 dark:text-slate-400">
                              {ent.country} · ×{ent.count}
                              {isZh
                                ? ` · ${ent.file_count}文件`
                                : ` · ${ent.file_count}f`}
                            </span>
                          </label>

                          <div className="flex items-center gap-1.5">
                            <span className="text-slate-400">→</span>
                            <input
                              type="text"
                              disabled={disabled || !checked}
                              value={currentMask}
                              onChange={(e) =>
                                onChangeEntityMask(eKey, e.target.value)
                              }
                              placeholder={ent.suggested_mask}
                              className={`w-44 rounded-lg border px-2.5 py-1 font-mono text-xs outline-none transition ${
                                isCustom
                                  ? "border-indigo-400 bg-indigo-50/50 text-indigo-900 focus:border-indigo-600 dark:border-indigo-500 dark:bg-indigo-950/40 dark:text-indigo-200"
                                  : "border-slate-200 bg-slate-50 text-slate-700 focus:border-indigo-500 focus:bg-white dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                              }`}
                            />
                            {isCustom && (
                              <button
                                type="button"
                                disabled={disabled}
                                onClick={() => onResetEntityMask(eKey)}
                                title={
                                  isZh
                                    ? `恢复默认替换词（${ent.suggested_mask}）`
                                    : `Reset to default (${ent.suggested_mask})`
                                }
                                className="flex h-6 w-6 items-center justify-center rounded-md text-slate-400 hover:bg-slate-100 hover:text-indigo-600 dark:hover:bg-slate-800 dark:hover:text-indigo-400"
                              >
                                <RotateCcw className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50/70 px-6 py-3.5 text-xs dark:border-slate-800 dark:bg-slate-950/40">
          <span className="text-slate-600 dark:text-slate-400">
            {isZh
              ? `已勾选 ${selectedCount} / ${detectedEntities.length} 项${
                  customizedCount > 0 ? ` · ${customizedCount} 项已自定义替换词` : ""
                }`
              : `${selectedCount} / ${detectedEntities.length} selected${
                  customizedCount > 0 ? ` · ${customizedCount} customized` : ""
                }`}
          </span>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl bg-indigo-600 px-4 py-1.5 font-semibold text-white shadow-xs hover:bg-indigo-700"
          >
            {isZh ? "完成并应用到本次脱敏" : "Done"}
          </button>
        </div>
      </div>
    </div>
  );
}
