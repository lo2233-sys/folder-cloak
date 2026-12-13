import { useRef, useState } from "react";
import { Clock, FileUp, Plus, SlidersHorizontal, Sparkles, Trash2 } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import type {
  ReplacementHistoryRecord,
  TermHistoryOption,
} from "../lib/history";
import type { ReplacementRule, TaskOptions } from "../types/engine";

interface RuleEditorProps {
  rules: ReplacementRule[];
  options: TaskOptions;
  disabled?: boolean;
  historyCount?: number;
  termHistoryIndex?: Map<string, TermHistoryOption[]>;
  historyRecords?: ReplacementHistoryRecord[];
  onRulesChange: (rules: ReplacementRule[]) => void;
  onOptionsChange: (options: TaskOptions) => void;
  onOpenHistory?: () => void;
  onApplyHistoryRecord?: (
    record: ReplacementHistoryRecord,
    mode: "align_and_merge" | "replace_rules",
  ) => void;
  onError: (msg: string) => void;
}

function createRule(find = "", replace = ""): ReplacementRule {
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    find,
    replace,
  };
}

export function RuleEditor({
  rules,
  options,
  disabled,
  historyCount = 0,
  termHistoryIndex,
  historyRecords,
  onRulesChange,
  onOptionsChange,
  onOpenHistory,
  onApplyHistoryRecord,
  onError,
}: RuleEditorProps) {
  const { t, locale } = useSettings();
  const isZh = locale === "zh-CN";
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [recentPickedBatch, setRecentPickedBatch] = useState<{
    ruleId: string;
    recordId: string;
    recordLabel: string;
  } | null>(null);

  const handleAddRule = () => {
    onRulesChange([...rules, createRule()]);
  };

  const handleUpdateRule = (
    id: string,
    field: "find" | "replace",
    value: string,
  ) => {
    onRulesChange(
      rules.map((r) => (r.id === id ? { ...r, [field]: value } : r)),
    );
  };

  const handleRemoveRule = (id: string) => {
    onRulesChange(rules.filter((r) => r.id !== id));
  };

  const handlePickHistoryOption = (ruleId: string, opt: TermHistoryOption) => {
    handleUpdateRule(ruleId, "replace", opt.replace);
    if (opt.pairCount > 1 && onApplyHistoryRecord) {
      setRecentPickedBatch({
        ruleId,
        recordId: opt.recordId,
        recordLabel: opt.recordLabel,
      });
    } else {
      setRecentPickedBatch(null);
    }
  };

  const handleSyncPickedBatch = (recordId: string) => {
    const rec = historyRecords?.find((r) => r.id === recordId);
    if (rec && onApplyHistoryRecord) {
      onApplyHistoryRecord(rec, "align_and_merge");
    }
    setRecentPickedBatch(null);
  };

  const handleImportFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    try {
      const text = await file.text();
      const imported: ReplacementRule[] = [];

      if (file.name.toLowerCase().endsWith(".json")) {
        const parsed = JSON.parse(text);
        const list = Array.isArray(parsed) ? parsed : parsed.rules;
        if (!Array.isArray(list)) {
          throw new Error("JSON must be an array of rules or contain a 'rules' field.");
        }
        for (const item of list) {
          if (item && typeof item.find === "string" && item.find.trim()) {
            imported.push(createRule(item.find, String(item.replace ?? "")));
          }
        }
      } else {
        for (const rawLine of text.split(/\r?\n/)) {
          const line = rawLine.trim();
          if (!line || line.startsWith("#")) continue;
          const sep = line.includes("\t") ? "\t" : ",";
          const idx = line.indexOf(sep);
          if (idx === -1) continue;
          const find = line.slice(0, idx).trim().replace(/^"|"$/g, "");
          const replace = line.slice(idx + 1).trim().replace(/^"|"$/g, "");
          if (find && find.toLowerCase() !== "find") {
            imported.push(createRule(find, replace));
          }
        }
      }

      if (imported.length === 0) {
        onError("No valid replacement rules found in imported file.");
        return;
      }
      onRulesChange([...rules.filter((r) => r.find.trim()), ...imported]);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to import rules.");
    }
  };

  const toggleOption = (key: keyof TaskOptions) => {
    onOptionsChange({
      ...options,
      [key]: !options[key],
    });
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-100">
          <SlidersHorizontal className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {t.step2Title}
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          {onOpenHistory && (
            <button
              type="button"
              disabled={disabled}
              onClick={onOpenHistory}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs font-medium text-amber-800 hover:bg-amber-100 disabled:opacity-50 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300 dark:hover:bg-amber-950"
            >
              <Clock className="h-3.5 w-3.5" />
              {isZh
                ? `历史替换${historyCount > 0 ? ` (${historyCount})` : ""}`
                : `History${historyCount > 0 ? ` (${historyCount})` : ""}`}
            </button>
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept=".json,.csv,.tsv,.txt"
            className="hidden"
            onChange={handleImportFile}
          />
          <button
            type="button"
            disabled={disabled}
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <FileUp className="h-3.5 w-3.5" />
            {t.importCsvJson}
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={handleAddRule}
            className="inline-flex items-center gap-1 rounded-lg bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50 dark:bg-indigo-950/60 dark:text-indigo-300 dark:hover:bg-indigo-950"
          >
            <Plus className="h-3.5 w-3.5" />
            {t.addRule}
          </button>
        </div>
      </div>

      <div className="max-h-64 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-700">
        <table className="w-full text-left text-xs">
          <thead className="sticky top-0 bg-slate-50 text-slate-500 dark:bg-slate-800 dark:text-slate-400">
            <tr>
              <th className="px-3 py-2 font-medium">{t.colFind}</th>
              <th className="px-3 py-2 font-medium">{t.colReplace}</th>
              <th className="w-12 px-2 py-2 text-center font-medium">
                {t.colAction}
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {rules.map((rule) => {
              const histOptions =
                rule.find.trim() && termHistoryIndex
                  ? termHistoryIndex.get(rule.find.trim().toLowerCase()) ?? []
                  : [];
              const showSyncBatch =
                recentPickedBatch && recentPickedBatch.ruleId === rule.id;

              return (
                <tr
                  key={rule.id}
                  className="align-top hover:bg-slate-50/60 dark:hover:bg-slate-800/40"
                >
                  <td className="px-2 py-1.5">
                    <input
                      type="text"
                      disabled={disabled}
                      value={rule.find}
                      onChange={(e) =>
                        handleUpdateRule(rule.id, "find", e.target.value)
                      }
                      placeholder={t.findPlaceholder}
                      className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                    />
                  </td>
                  <td className="px-2 py-1.5">
                    <input
                      type="text"
                      disabled={disabled}
                      value={rule.replace}
                      onChange={(e) =>
                        handleUpdateRule(rule.id, "replace", e.target.value)
                      }
                      placeholder={t.replacePlaceholder}
                      className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                    />
                    {histOptions.length > 0 && (
                      <div className="mt-1 flex flex-wrap items-center gap-1">
                        <span className="text-[10px] text-slate-400">
                          {isZh ? "历史:" : "Hist:"}
                        </span>
                        {histOptions.slice(0, 5).map((opt) => {
                          const active = rule.replace === opt.replace;
                          return (
                            <button
                              key={`${opt.recordId}-${opt.replace}`}
                              type="button"
                              disabled={disabled}
                              onClick={() =>
                                handlePickHistoryOption(rule.id, opt)
                              }
                              title={
                                isZh
                                  ? `来自历史方案「${opt.recordLabel}」（共 ${opt.pairCount} 词）`
                                  : `From "${opt.recordLabel}" (${opt.pairCount} terms)`
                              }
                              className={`rounded px-1.5 py-0.5 font-mono text-[10px] transition ${
                                active
                                  ? "bg-indigo-600 font-semibold text-white"
                                  : "bg-slate-100 text-slate-600 hover:bg-indigo-100 hover:text-indigo-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-indigo-950 dark:hover:text-indigo-300"
                              }`}
                            >
                              {opt.replace}
                            </button>
                          );
                        })}
                        {showSyncBatch && (
                          <button
                            type="button"
                            disabled={disabled}
                            onClick={() =>
                              handleSyncPickedBatch(recentPickedBatch.recordId)
                            }
                            className="inline-flex items-center gap-0.5 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 hover:bg-amber-200 dark:bg-amber-950/70 dark:text-amber-300"
                          >
                            <Sparkles className="h-2.5 w-2.5" />
                            {isZh
                              ? `同步「${recentPickedBatch.recordLabel}」其余词`
                              : `Sync "${recentPickedBatch.recordLabel}"`}
                          </button>
                        )}
                      </div>
                    )}
                  </td>
                  <td className="px-2 py-1.5 text-center">
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() => handleRemoveRule(rule.id)}
                      className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-40 dark:hover:bg-rose-950/50 dark:hover:text-rose-400"
                      title={t.deleteRule}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              );
            })}
            {rules.length === 0 && (
              <tr>
                <td
                  colSpan={3}
                  className="px-3 py-5 text-center text-xs text-slate-400 dark:text-slate-500"
                >
                  {t.emptyRules}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3">
        {(
          [
            ["rename_files", t.optRenameFiles],
            ["rename_dirs", t.optRenameDirs],
            ["replace_content", t.optReplaceContent],
            ["clear_metadata", t.optClearMetadata],
            ["case_sensitive", t.optCaseSensitive],
            ["anonymous_mode", t.optAnonymousMode],
          ] as Array<[keyof TaskOptions, string]>
        ).map(([key, label]) => (
          <label
            key={key}
            className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs text-slate-700 hover:border-indigo-300 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-200 dark:hover:border-indigo-500"
          >
            <input
              type="checkbox"
              disabled={disabled}
              checked={Boolean(options[key])}
              onChange={() => toggleOption(key)}
              className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500 dark:border-slate-600"
            />
            <span>{label}</span>
          </label>
        ))}
      </div>
    </section>
  );
}
