import { useMemo, useState } from "react";
import {
  ArrowRight,
  ChevronLeft,
  CircleHelp,
  RotateCcw,
  Search,
  SlidersHorizontal,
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
  typeLabel,
} from "../lib/privacy";
import type {
  DetectedEntityItem,
  PrivacyEntityType,
  ScanResult,
} from "../types/engine";
import { OriginalPane } from "./OriginalPane";

interface EntityReviewProps {
  scan: ScanResult;
  substitutions: { find: string; replace: string; case_sensitive?: boolean }[];
  suffix: string;
  outputDir: string;
  entities: DetectedEntityItem[];
  selected: Set<string>;
  excludedPaths: Set<string>;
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
  onBack: () => void;
  onOptions: () => void;
  onScope: () => void;
}

type Filter = PrivacyEntityType | "all" | "review" | "manual";

function searchable(text: string) {
  return text
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\s‐‑–—-]/g, "");
}

export function EntityReview({
  scan,
  entities,
  selected,
  excludedPaths,
  masks,
  history,
  terms,
  disabled,
  substitutions,
  suffix,
  outputDir,
  onSelect,
  onMask,
  onHistory,
  onBack,
  onOptions,
  onScope,
}: EntityReviewProps) {
  const { locale } = useSettings();
  const zh = locale === "zh-CN";
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [focused, setFocused] = useState("");
  const [limit, setLimit] = useState(100);
  const [previous, setPrevious] = useState<{ key: string; id: string } | null>(
    null,
  );
  const counts = useMemo(() => {
    const totals = new Map<Filter, number>([["all", entities.length]]);
    for (const ent of entities) {
      const category =
        ent.manual_index !== undefined ? "manual" : ent.entity_type;
      totals.set(category, 1 + (totals.get(category) ?? 0));
      if (needsReview(ent))
        totals.set("review", 1 + (totals.get("review") ?? 0));
    }
    return totals;
  }, [entities]);
  const visible = useMemo(() => {
    const q = searchable(query);
    return entities.filter((ent) => {
      if (filter === "review" && !needsReview(ent)) return false;
      const category =
        ent.manual_index !== undefined ? "manual" : ent.entity_type;
      if (filter !== "all" && filter !== "review" && filter !== category)
        return false;
      return (
        !q ||
        [
          ent.value,
          ...(ent.variants ?? []),
          masks[makeEntityKey(ent)] ?? ent.suggested_mask,
          ...ent.locations.map((l) =>
            l.path === "." ? scan.source_name : l.path,
          ),
        ].some((s) => searchable(s).includes(q))
      );
    });
  }, [entities, filter, query, masks, scan.source_name]);
  const checked = visible.filter((ent) =>
    selected.has(makeEntityKey(ent)),
  ).length;
  const allChecked = !!visible.length && checked === visible.length;
  const filters: Filter[] = ["all", "review", "manual", ...PRIVACY_TYPES];
  const active =
    visible.find((ent) => makeEntityKey(ent) === focused) ?? visible[0];
  const activeKey = active ? makeEntityKey(active) : "";
  const label = (type: Filter) => {
    if (type === "all") return zh ? "全部" : "All";
    if (type === "review") return zh ? "待确认" : "Review";
    if (type === "manual") return zh ? "手动" : "Manual";
    if (type === "other") return zh ? "其他" : "Sites";
    return typeLabel(type, locale);
  };
  return (
    <main className="work-area">
      <section className="term-list">
        <div className="term-top">
          <div className="review-title">
            <button
              className="icon-button"
              onClick={onBack}
              title={zh ? "返回选择文件" : "Back to files"}
            >
              <ChevronLeft size={20} />
            </button>
            <h1>{zh ? "核对识别结果" : "Review matches"}</h1>
            <button className="text-button push" onClick={onOptions}>
              <SlidersHorizontal size={15} />
              {zh ? "识别设置" : "Detection"}
            </button>
          </div>
          <label className="find-field">
            <Search size={16} />
            <input
              type="search"
              aria-label={zh ? "搜索识别结果" : "Search matches"}
              placeholder={
                zh
                  ? "搜索原词、替换内容或文件名"
                  : "Search terms, replacements or files"
              }
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setLimit(100);
              }}
            />
          </label>
          <div className="filter-tabs">
            {filters
              .filter((t) => counts.has(t))
              .map((type) => (
                <button
                  key={type}
                  aria-pressed={type === filter}
                  onClick={() => {
                    setFilter(type);
                    setLimit(100);
                  }}
                >
                  {label(type)} {counts.get(type)}
                </button>
              ))}
          </div>
        </div>
        <div className="term-row column-names">
          <input
            type="checkbox"
            aria-label={
              zh ? "勾选或取消当前筛选结果" : "Toggle filtered results"
            }
            ref={(e) => {
              if (e) e.indeterminate = checked > 0 && !allChecked;
            }}
            checked={allChecked}
            disabled={disabled || !visible.length}
            onChange={(e) =>
              onSelect(visible.map(makeEntityKey), e.target.checked)
            }
          />
          <span>{zh ? "原文" : "Original"}</span>
          <span />
          <span>{zh ? "替换为" : "Replace with"}</span>
        </div>
        <div className="term-rows" key={filter + query}>
          {visible.slice(0, limit).map((ent) => {
            const key = makeEntityKey(ent);
            const picked = selected.has(key);
            const custom = masks[key] !== undefined;
            const value = ent.value.replace(/\s*[\r\n]\s*/g, " ");
            const loc = ent.locations[0];
            const category = label(
              ent.manual_index === undefined ? ent.entity_type : "manual",
            );
            const where =
              ent.count > 1
                ? zh
                  ? ent.count +
                    " 处" +
                    (ent.path_count > 1
                      ? " · " + ent.path_count + " 个位置"
                      : "")
                  : ent.count + " matches"
                : loc?.page
                  ? zh
                    ? "第 " + loc.page + " 页"
                    : "p. " + loc.page
                  : (loc?.cell ??
                    (loc?.source === "directory" || loc?.source === "root"
                      ? zh
                        ? "文件夹名"
                        : "Folder"
                      : loc?.source === "name"
                        ? zh
                          ? "文件名"
                          : "Name"
                        : null));
            const alternatives =
              terms.get(ent.value.trim().toLowerCase()) ?? [];
            const recent =
              previous?.key === key
                ? history.find((r) => r.id === previous.id)
                : null;
            return (
              <div
                className={
                  "term-row" +
                  (key === activeKey ? " focused" : "") +
                  (!picked ? " kept" : "")
                }
                key={key}
                onClick={() => setFocused(key)}
              >
                <input
                  aria-label={value}
                  type="checkbox"
                  disabled={disabled}
                  checked={picked}
                  onChange={(e) => onSelect([key], e.target.checked)}
                />
                <button
                  className="term-name"
                  title={value}
                  onClick={() => setFocused(key)}
                  aria-pressed={key === activeKey}
                >
                  <strong>{value}</strong>
                  <small>
                    {[where, category].filter(Boolean).join(" · ")}
                    {needsReview(ent) && (
                      <span
                        className="review-dot"
                        title={zh ? "待确认" : "Check"}
                      >
                        <CircleHelp size={12} />
                      </span>
                    )}
                  </small>
                </button>
                <ArrowRight size={15} className="term-arrow" />
                <div className="edit-term">
                  {picked ? (
                    <div className="edit-field">
                      <input
                        type="text"
                        aria-label={
                          zh ? value + " 替换为" : "Replacement for " + value
                        }
                        value={masks[key] ?? ent.suggested_mask}
                        onFocus={() => setFocused(key)}
                        disabled={disabled}
                        placeholder={zh ? "清空原文" : "Clear"}
                        onChange={(e) => onMask(key, e.target.value)}
                      />
                      {custom && (
                        <button
                          title={zh ? "恢复建议" : "Reset"}
                          onClick={() => onMask(key)}
                        >
                          <RotateCcw size={13} />
                        </button>
                      )}
                    </div>
                  ) : (
                    <button
                      className="keep-value"
                      onClick={() => onSelect([key], true)}
                    >
                      {zh ? "保留原文" : "Keep original"}
                    </button>
                  )}
                  {alternatives.length > 0 && key === activeKey && (
                    <details className="term-history">
                      <summary>{zh ? "历史替换" : "History"}</summary>
                      {alternatives.map((o) => (
                        <button
                          key={o.recordId}
                          title={o.recordLabel}
                          onClick={() => {
                            onMask(key, o.replace);
                            onSelect([key], true);
                            setPrevious({ key, id: o.recordId });
                          }}
                        >
                          {o.replace || (zh ? "清空" : "Clear")}
                        </button>
                      ))}
                      {recent && recent.pairs.length > 1 && (
                        <button
                          onClick={() => onHistory(recent, "align_and_merge")}
                        >
                          {zh ? "同步这组替换" : "Use this set"}
                        </button>
                      )}
                    </details>
                  )}
                </div>
              </div>
            );
          })}
          {!visible.length && (
            <p className="no-term">
              {zh ? "没有符合条件的结果" : "No matching terms"}
            </p>
          )}
          {visible.length > limit && (
            <button
              className="more-terms"
              onClick={() => setLimit((n) => n + 100)}
            >
              {zh ? "继续显示" : "Show more"} ({visible.length - limit})
            </button>
          )}
        </div>
      </section>
      {active ? (
        <OriginalPane
          scan={scan}
          item={active}
          substitutions={substitutions}
          suffix={suffix}
          outputDir={outputDir}
          excludedPaths={excludedPaths}
        />
      ) : (
        <aside className="empty-result">
          <Search size={32} />
          <h2>
            {zh
              ? entities.length
                ? "试试其他筛选条件"
                : "未找到需要替换的词"
              : entities.length
                ? "Try another filter"
                : "No terms detected"}
          </h2>
          <p>
            {zh
              ? scan.summary.total_files_scanned + " 份文件已扫描"
              : scan.summary.total_files_scanned + " files scanned"}
          </p>
          <button className="tool-button" onClick={onScope}>
            {zh ? "查看文件与表格" : "Check files and columns"}
          </button>
        </aside>
      )}
    </main>
  );
}
