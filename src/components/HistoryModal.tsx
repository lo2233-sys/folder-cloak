import { useMemo, useState } from "react";
import {
  Check,
  Clock,
  Pencil,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import {
  formatHistoryTime,
  type ReplacementHistoryRecord,
} from "../lib/history";

interface HistoryModalProps {
  open: boolean;
  records: ReplacementHistoryRecord[];
  activeScanValues?: Set<string>;
  disabled?: boolean;
  onClose: () => void;
  onApplyRecord: (
    record: ReplacementHistoryRecord,
    mode: "align_and_merge" | "replace_rules",
  ) => void;
  onRenameRecord: (recordId: string, newLabel: string) => void;
  onDeleteRecord: (recordId: string) => void;
  onClearAll: () => void;
}

export function HistoryModal({
  open,
  records,
  activeScanValues,
  disabled,
  onClose,
  onApplyRecord,
  onRenameRecord,
  onDeleteRecord,
  onClearAll,
}: HistoryModalProps) {
  const { locale } = useSettings();
  const isZh = locale === "zh-CN";

  const [query, setQuery] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingLabel, setEditingLabel] = useState("");
  const [confirmClear, setConfirmClear] = useState(false);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return records;
    return records.filter(
      (rec) =>
        rec.label.toLowerCase().includes(q) ||
        rec.sourceName.toLowerCase().includes(q) ||
        rec.pairs.some(
          (p) =>
            p.find.toLowerCase().includes(q) ||
            p.replace.toLowerCase().includes(q),
        ),
    );
  }, [records, query]);

  if (!open) return null;

  const startEdit = (rec: ReplacementHistoryRecord) => {
    setEditingId(rec.id);
    setEditingLabel(rec.label);
  };

  const commitEdit = (recordId: string) => {
    const trimmed = editingLabel.trim();
    if (trimmed) {
      onRenameRecord(recordId, trimmed);
    }
    setEditingId(null);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="flex max-h-[86vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900 dark:text-slate-100">
              <Clock className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              {isZh ? "历史替换记录（按批次复用）" : "Replacement History"}
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              {isZh
                ? "每次执行脱敏会自动记录本批次的词条映射（仅存本机）。可按原词筛选不同历史方案，一键整套复用。"
                : "Each redaction run is saved locally. Filter by any term to compare variants and reapply an entire batch in one click."}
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

        {/* Search bar */}
        <div className="flex items-center gap-2 border-b border-slate-200 bg-slate-50/70 px-6 py-3 dark:border-slate-800 dark:bg-slate-950/40">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={
                isZh
                  ? "按原词、替换词或方案名筛选（例如：白鹤滩、bht-1、BHT）..."
                  : "Filter by term, replacement, or batch name..."
              }
              className="w-full rounded-xl border border-slate-200 bg-white py-2 pr-3 pl-9 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            />
          </div>
          {records.length > 0 && (
            <button
              type="button"
              disabled={disabled}
              onClick={() => {
                if (!confirmClear) {
                  setConfirmClear(true);
                  return;
                }
                onClearAll();
                setConfirmClear(false);
              }}
              onBlur={() => setConfirmClear(false)}
              className={`shrink-0 rounded-xl border px-3 py-2 text-xs font-medium transition ${
                confirmClear
                  ? "border-rose-500 bg-rose-600 text-white hover:bg-rose-700"
                  : "border-slate-200 bg-white text-slate-600 hover:border-rose-300 hover:text-rose-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
              }`}
            >
              {confirmClear
                ? isZh
                  ? "确认清空全部？"
                  : "Confirm Clear All?"
                : isZh
                  ? "清空历史"
                  : "Clear All"}
            </button>
          )}
        </div>

        {/* Record list */}
        <div className="flex-1 space-y-3 overflow-y-auto px-6 py-4">
          {records.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-200 px-6 py-12 text-center text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
              {isZh
                ? "暂无历史替换记录。完成任意一次脱敏后，会自动在这里保存该批次的替换词方案。"
                : "No replacement history yet. Completed redaction runs will appear here automatically."}
            </div>
          ) : filtered.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-200 px-6 py-10 text-center text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
              {isZh ? "没有匹配的历史记录。" : "No matching history records."}
            </div>
          ) : (
            filtered.map((rec) => {
              const overlapCount = activeScanValues
                ? rec.pairs.filter((p) =>
                    activeScanValues.has(p.find.trim().toLowerCase()),
                  ).length
                : 0;
              const isEditing = editingId === rec.id;
              const q = query.trim().toLowerCase();

              return (
                <div
                  key={rec.id}
                  className="rounded-xl border border-slate-200 bg-white p-4 transition hover:border-indigo-200 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-indigo-900"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex min-w-0 flex-1 items-center gap-2">
                      {isEditing ? (
                        <div className="flex items-center gap-1.5">
                          <input
                            type="text"
                            autoFocus
                            value={editingLabel}
                            onChange={(e) => setEditingLabel(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") commitEdit(rec.id);
                              if (e.key === "Escape") setEditingId(null);
                            }}
                            className="rounded-md border border-indigo-400 bg-white px-2 py-0.5 text-xs font-semibold text-slate-900 outline-none dark:bg-slate-800 dark:text-slate-100"
                          />
                          <button
                            type="button"
                            onClick={() => commitEdit(rec.id)}
                            className="rounded p-1 text-emerald-600 hover:bg-emerald-50 dark:hover:bg-emerald-950"
                          >
                            <Check className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ) : (
                        <>
                          <span className="truncate text-sm font-semibold text-slate-800 dark:text-slate-100">
                            {rec.label}
                          </span>
                          <button
                            type="button"
                            onClick={() => startEdit(rec)}
                            title={isZh ? "重命名方案" : "Rename batch"}
                            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
                          >
                            <Pencil className="h-3 w-3" />
                          </button>
                        </>
                      )}

                      <span className="shrink-0 text-[11px] text-slate-400">
                        {formatHistoryTime(rec.timestamp, isZh)} ·{" "}
                        {isZh
                          ? `${rec.pairs.length} 组词`
                          : `${rec.pairs.length} terms`}
                      </span>

                      {overlapCount > 0 && (
                        <span className="shrink-0 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300">
                          {isZh
                            ? `命中当前扫描 ${overlapCount} 词`
                            : `${overlapCount} matched in scan`}
                        </span>
                      )}
                    </div>

                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => {
                          onApplyRecord(rec, "align_and_merge");
                          onClose();
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                        title={
                          isZh
                            ? "将此批次的替换词同步到当前预览与规则表（保留其他规则）"
                            : "Apply & align this batch's replacements into current rules and preview"
                        }
                      >
                        <Sparkles className="h-3 w-3" />
                        {isZh ? "套用此方案" : "Apply Batch"}
                      </button>
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => {
                          onApplyRecord(rec, "replace_rules");
                          onClose();
                        }}
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                        title={
                          isZh
                            ? "用此批次词条完全覆盖当前手动规则表"
                            : "Replace current manual rules with this batch"
                        }
                      >
                        {isZh ? "覆盖规则表" : "Load as Rules"}
                      </button>
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => onDeleteRecord(rec.id)}
                        title={isZh ? "删除此条历史" : "Delete record"}
                        className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-950/50 dark:hover:text-rose-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>

                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {rec.pairs.slice(0, 24).map((p, idx) => {
                      const isHit =
                        Boolean(q) &&
                        (p.find.toLowerCase().includes(q) ||
                          p.replace.toLowerCase().includes(q));
                      const inScan = activeScanValues?.has(
                        p.find.trim().toLowerCase(),
                      );
                      return (
                        <span
                          key={`${p.find}-${idx}`}
                          className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-mono text-[11px] ${
                            isHit
                              ? "border-amber-400 bg-amber-50 text-amber-900 dark:border-amber-600 dark:bg-amber-950/50 dark:text-amber-200"
                              : inScan
                                ? "border-indigo-200 bg-indigo-50/70 text-indigo-900 dark:border-indigo-800 dark:bg-indigo-950/40 dark:text-indigo-200"
                                : "border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-300"
                          }`}
                        >
                          <span>{p.find}</span>
                          <span className="text-slate-400">→</span>
                          <span className="font-semibold text-indigo-600 dark:text-indigo-400">
                            {p.replace}
                          </span>
                        </span>
                      );
                    })}
                    {rec.pairs.length > 24 && (
                      <span className="px-1.5 py-0.5 text-[11px] text-slate-400">
                        {isZh
                          ? `…另有 ${rec.pairs.length - 24} 组`
                          : `…+${rec.pairs.length - 24} more`}
                      </span>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
