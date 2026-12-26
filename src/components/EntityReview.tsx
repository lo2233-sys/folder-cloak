import { useMemo, useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  FileSearch,
  RotateCcw,
  Search,
} from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import type {
  ReplacementHistoryRecord,
  TermHistoryOption,
} from "../lib/history";
import {
  PRIVACY_TYPES,
  makeEntityKey,
  needsReview,
  sourceLabel,
  typeLabel,
} from "../lib/privacy";
import type { DetectedEntityItem, PrivacyEntityType } from "../types/engine";

interface EntityReviewProps {
  entities: DetectedEntityItem[];
  selected: Set<string>;
  masks: Record<string, string>;
  history: ReplacementHistoryRecord[];
  terms: Map<string, TermHistoryOption[]>;
  disabled: boolean;
  onSelect: (keys: string[], checked: boolean) => void;
  onMask: (key: string, mask?: string) => void;
  onHistory: (
    record: ReplacementHistoryRecord,
    mode: "align_and_merge",
  ) => void;
}

type Filter = PrivacyEntityType | "all" | "review";

function searchable(text: string) {
  return text
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\s‐‑–—-]/g, "");
}

export function EntityReview({
  entities,
  selected,
  masks,
  history,
  terms,
  disabled,
  onSelect,
  onMask,
  onHistory,
}: EntityReviewProps) {
  const { locale } = useSettings();
  const zh = locale === "zh-CN";
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(100);
  const [previous, setPrevious] = useState<{ key: string; id: string } | null>(
    null,
  );
  const counts = useMemo(() => {
    const totals = new Map<Filter, number>([["all", entities.length]]);
    for (const ent of entities) {
      totals.set(ent.entity_type, 1 + (totals.get(ent.entity_type) ?? 0));
      if (needsReview(ent))
        totals.set("review", 1 + (totals.get("review") ?? 0));
    }
    return totals;
  }, [entities]);
  const visible = useMemo(() => {
    const q = searchable(query);
    return entities.filter((ent) => {
      if (filter === "review" && !needsReview(ent)) return false;
      if (filter !== "all" && filter !== "review" && filter !== ent.entity_type)
        return false;
      return (
        !q ||
        [
          ent.value,
          ...(ent.variants ?? []),
          masks[makeEntityKey(ent)] ?? ent.suggested_mask,
          ...(ent.locations ?? []).map((loc) => loc.path),
        ].some((s) => searchable(s).includes(q))
      );
    });
  }, [entities, filter, query, masks]);

  if (entities.length === 0) return null;
  const checked = visible.filter((ent) =>
    selected.has(makeEntityKey(ent)),
  ).length;
  const allChecked = !!visible.length && checked === visible.length;
  const filters: Filter[] = ["all", "review", ...PRIVACY_TYPES];

  return (
    <section className="scroll-mt-20 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-4">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <FileSearch className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {zh ? "核对识别结果" : "Review detected terms"}
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          {history.length > 0 && (
            <select
              aria-label={zh ? "套用历史替换" : "Use previous replacements"}
              disabled={disabled}
              value=""
              onChange={(e) => {
                const record = history.find((r) => r.id === e.target.value);
                if (record) onHistory(record, "align_and_merge");
              }}
              className="max-w-48 rounded-lg border border-slate-200 bg-transparent px-2 py-1.5 text-xs dark:border-slate-700"
            >
              <option value="">
                {zh ? "套用历史替换" : "Use previous replacements"}
              </option>
              {history.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          )}
          <label className="relative">
            <Search className="absolute left-2.5 top-2 h-4 w-4 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setLimit(100);
              }}
              aria-label={zh ? "搜索识别结果" : "Search results"}
              placeholder={
                zh ? "搜索原词、替换词或文件名" : "Search terms or files"
              }
              className="w-60 max-w-full rounded-lg border border-slate-200 bg-transparent py-2 pl-8 pr-3 text-xs dark:border-slate-700"
            />
          </label>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-1.5 px-5 py-3">
        {filters
          .filter((type) => counts.has(type))
          .map((type) => (
            <button
              key={type}
              type="button"
              aria-pressed={filter === type}
              onClick={() => {
                setFilter(type);
                setLimit(100);
              }}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                filter === type
                  ? "bg-indigo-600 text-white"
                  : type === "review"
                    ? "bg-amber-50 text-amber-800 dark:bg-amber-950 dark:text-amber-200"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
              }`}
            >
              {type === "all"
                ? zh
                  ? "全部"
                  : "All"
                : type === "review"
                  ? zh
                    ? "待确认"
                    : "Review"
                  : typeLabel(type, locale)}{" "}
              <span className="ml-1.5 tabular-nums">{counts.get(type)}</span>
            </button>
          ))}
      </div>
      <div className="max-h-[47vh] overflow-auto border-t border-slate-200 dark:border-slate-800">
        <table className="w-full table-fixed text-left text-xs">
          <thead className="sticky top-0 z-[1] bg-slate-50 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            <tr>
              <th className="w-[29%] px-5 py-2.5 font-medium">
                <label className="flex cursor-pointer items-center gap-3">
                  <input
                    type="checkbox"
                    ref={(node) => {
                      if (node) node.indeterminate = checked > 0 && !allChecked;
                    }}
                    aria-label={
                      zh ? "勾选或取消当前筛选结果" : "Toggle filtered results"
                    }
                    checked={allChecked}
                    disabled={disabled || !visible.length}
                    onChange={(e) =>
                      onSelect(visible.map(makeEntityKey), e.target.checked)
                    }
                  />
                  {zh ? "原文" : "Original"} · {checked}/{visible.length}
                </label>
              </th>
              <th className="w-[26%] py-2.5 pr-3 font-medium">
                {zh ? "替换为" : "Replace with"}
              </th>
              <th className="w-[15%] py-2.5 pr-3 font-medium">
                {zh ? "类型" : "Type"}
              </th>
              <th className="py-2.5 pr-5 font-medium">
                {zh ? "出现位置" : "Source"}
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {visible.slice(0, limit).map((ent) => {
              const key = makeEntityKey(ent);
              const active = selected.has(key);
              const custom = masks[key] !== undefined;
              const options = terms.get(ent.value.trim().toLowerCase()) ?? [];
              const recent =
                previous?.key === key
                  ? history.find((r) => r.id === previous.id)
                  : null;
              const places = (ent.locations ?? []).map((loc) =>
                sourceLabel(loc, zh),
              );
              const value = ent.value.replace(/\s*\n\s*/g, " ");
              return (
                <tr
                  key={key}
                  className="hover:bg-slate-50/80 dark:hover:bg-slate-800/40"
                >
                  <td className="px-5 py-2.5">
                    <div className="flex items-center gap-3">
                      <input
                        type="checkbox"
                        disabled={disabled}
                        checked={active}
                        id={`entity-${encodeURIComponent(key)}`}
                        aria-label={value}
                        onChange={(e) => onSelect([key], e.target.checked)}
                      />
                      <span className="min-w-0">
                        <label
                          htmlFor={`entity-${encodeURIComponent(key)}`}
                          className="cursor-pointer break-all text-[13px] font-medium tabular-nums"
                        >
                          {value}
                        </label>
                        {ent.variants && (
                          <details className="mt-1 text-slate-500 dark:text-slate-400">
                            <summary className="cursor-pointer">
                              {zh
                                ? `${ent.variants.length} 种写法`
                                : `${ent.variants.length} variants`}
                            </summary>
                            {ent.variants.map((v) => (
                              <span key={v} className="block break-all">
                                {v}
                              </span>
                            ))}
                          </details>
                        )}
                      </span>
                    </div>
                  </td>
                  <td className="py-2 pr-3">
                    {active ? (
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          aria-label={
                            zh ? `${value} 替换为` : `Replacement for ${value}`
                          }
                          disabled={disabled}
                          value={masks[key] ?? ent.suggested_mask}
                          onChange={(e) => onMask(key, e.target.value)}
                          placeholder={zh ? "清空原文" : "Clear text"}
                          className={`w-full min-w-0 rounded-lg border bg-transparent px-2.5 py-1.5 tabular-nums ${
                            custom
                              ? "border-indigo-400 text-indigo-700 dark:text-indigo-200"
                              : "border-slate-200 dark:border-slate-700"
                          }`}
                        />
                        {custom && (
                          <button
                            type="button"
                            disabled={disabled}
                            title={zh ? "恢复建议" : "Reset"}
                            onClick={() => onMask(key)}
                            className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-700"
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    ) : (
                      <span className="text-slate-500 dark:text-slate-400">
                        {zh ? "保留原文" : "Keep original"}
                      </span>
                    )}
                    {options.length > 0 && (
                      <details className="mt-1">
                        <summary className="cursor-pointer text-indigo-700 dark:text-indigo-300">
                          {zh ? "历史替换" : "History"}
                        </summary>
                        {options.map((opt) => (
                          <button
                            type="button"
                            key={opt.recordId + opt.replace}
                            disabled={disabled}
                            title={opt.recordLabel}
                            className="mr-1 mt-1 break-all rounded bg-slate-100 px-2 py-1 dark:bg-slate-800"
                            onClick={() => {
                              onMask(key, opt.replace);
                              onSelect([key], true);
                              setPrevious({ key, id: opt.recordId });
                            }}
                          >
                            {opt.replace || (zh ? "清空" : "Clear")}
                          </button>
                        ))}
                        {recent && recent.pairs.length > 1 && (
                          <button
                            className="mt-2 flex items-center gap-1 text-indigo-700 dark:text-indigo-300"
                            disabled={disabled}
                            onClick={() => onHistory(recent, "align_and_merge")}
                          >
                            <ArrowRight className="h-3 w-3" />
                            {zh ? "同步这组替换" : "Apply this set"}
                          </button>
                        )}
                      </details>
                    )}
                  </td>
                  <td className="py-2 pr-3 text-slate-600 dark:text-slate-300">
                    {typeLabel(ent.entity_type, locale)}
                    {needsReview(ent) && (
                      <span className="mt-1 block text-amber-700 dark:text-amber-300">
                        {zh ? "待确认" : "Review"}
                      </span>
                    )}
                  </td>
                  <td className="break-all py-2 pr-5 leading-5 text-slate-600 dark:text-slate-300">
                    {places[0]}
                    {places.length > 1 ? (
                      <details className="group">
                        <summary className="flex cursor-pointer list-none items-center gap-1 text-indigo-700 dark:text-indigo-300">
                          <ChevronDown className="h-3.5 w-3.5 group-open:rotate-180" />
                          {zh
                            ? `共 ${ent.count} 处`
                            : `${ent.count} occurrences`}
                        </summary>
                        {places.slice(1).map((s) => (
                          <div key={s}>{s}</div>
                        ))}
                        {places.length === 8 &&
                          ent.count > 8 &&
                          (zh
                            ? "仅列出前 8 个位置"
                            : "First 8 locations shown")}
                      </details>
                    ) : (
                      ent.count > 1 && ` × ${ent.count}`
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!visible.length && (
          <p className="p-8 text-center text-sm text-slate-500">
            {zh ? "没有符合条件的结果" : "No results"}
          </p>
        )}
        {visible.length > limit && (
          <button
            type="button"
            onClick={() => setLimit((n) => n + 100)}
            className="w-full py-3 text-xs text-indigo-700 dark:text-indigo-300"
          >
            {zh
              ? `继续显示，还有 ${visible.length - limit} 项`
              : `Show more (${visible.length - limit} remaining)`}
          </button>
        )}
      </div>
    </section>
  );
}
