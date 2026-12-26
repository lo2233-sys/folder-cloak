import { CopyCheck, Table2 } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import { isExcluded, makeColumnKey, typeLabel } from "../lib/privacy";
import type { TableColumnProfile, TableColumnStrategy } from "../types/engine";

interface ColumnPreviewProps {
  tableColumns: TableColumnProfile[];
  columnStrategies: Record<string, TableColumnStrategy>;
  excludedPaths: Set<string>;
  disabled?: boolean;
  onChangeColumnStrategy: (
    colKey: string,
    strategy: TableColumnStrategy,
  ) => void;
  onSyncSchemaStrategy: (
    schemaSignature: string,
    colIndex: number,
    strategy: TableColumnStrategy,
  ) => void;
}

export function ColumnPreview({
  tableColumns,
  columnStrategies,
  excludedPaths,
  disabled,
  onChangeColumnStrategy,
  onSyncSchemaStrategy,
}: ColumnPreviewProps) {
  const { locale } = useSettings();
  const isZh = locale === "zh-CN";

  if (!tableColumns.length) return null;

  // Count how many files share each schema_signature for 1-click sync
  const schemaFileCounts: Record<string, Set<string>> = {};
  for (const col of tableColumns) {
    if (!schemaFileCounts[col.schema_signature]) {
      schemaFileCounts[col.schema_signature] = new Set();
    }
    schemaFileCounts[col.schema_signature].add(col.path);
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-100">
          <Table2 className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {isZh
            ? `表格中的敏感列（共 ${tableColumns.length} 列）`
            : `Sensitive columns (${tableColumns.length} columns)`}
        </h2>
        <span className="text-[11px] text-slate-500 dark:text-slate-400">
          {isZh
            ? "按列选择处理方式，跳过此列仍会执行全文替换规则。"
            : "Skipping a column does not disable global rules."}
        </span>
      </div>

      <div className="space-y-2.5">
        {tableColumns.map((col) => {
          const excluded = isExcluded(col.path, excludedPaths);
          const colKey = makeColumnKey(col);
          const strategy = columnStrategies[colKey] ?? col.default_strategy;
          const siblingCount =
            schemaFileCounts[col.schema_signature]?.size ?? 1;

          return (
            <div
              key={colKey}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/70 px-4 py-3 text-xs dark:border-slate-700 dark:bg-slate-800/50"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-indigo-100 px-1.5 py-0.5 text-[11px] font-semibold text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300">
                    {typeLabel(col.entity_type, locale)}
                  </span>
                  {(excluded || col.default_strategy === "skip") && (
                    <span className="text-amber-700 dark:text-amber-300">
                      {excluded
                        ? isZh
                          ? "文件未勾选"
                          : "File skipped"
                        : isZh
                          ? "推测列，需核对"
                          : "Review inferred column"}
                    </span>
                  )}
                  <span className="break-all font-semibold text-slate-800 dark:text-slate-100">
                    {col.path} / {col.sheet} / [{col.col_letter}
                    {isZh ? "列" : ""}: {col.header}]
                  </span>
                  <span className="text-[11px] text-slate-500 dark:text-slate-400">
                    {col.row_start && col.row_end
                      ? isZh
                        ? `第 ${col.row_start}–${col.row_end} 行（约 ${col.estimated_rows.toLocaleString()} 行）`
                        : `Rows ${col.row_start}–${col.row_end} (~${col.estimated_rows.toLocaleString()})`
                      : isZh
                        ? `约 ${col.estimated_rows.toLocaleString()} 行`
                        : `~${col.estimated_rows.toLocaleString()} rows`}
                  </span>
                </div>

                {col.samples.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1.5 text-[11px] text-slate-600 dark:text-slate-300">
                    {col.samples.map((s, i) => (
                      <span
                        key={i}
                        className="rounded bg-white px-2 py-0.5 font-mono shadow-2xs dark:bg-slate-900"
                      >
                        {s.original} →{" "}
                        <span className="text-indigo-600 dark:text-indigo-400">
                          {strategy === "clear_column"
                            ? isZh
                              ? "(清空)"
                              : "(clear)"
                            : strategy === "skip"
                              ? s.original
                              : strategy === "consistent_code"
                                ? `${col.entity_type.toUpperCase()}_000${i + 1}`
                                : s.masked}
                        </span>
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <select
                  disabled={disabled || excluded}
                  value={strategy}
                  onChange={(e) =>
                    onChangeColumnStrategy(
                      colKey,
                      e.target.value as TableColumnStrategy,
                    )
                  }
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 outline-none focus:border-indigo-500 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100"
                >
                  <option value="partial_mask">
                    {isZh
                      ? "保留格式局部打码（推荐）"
                      : "Partial Mask (Default)"}
                  </option>
                  <option value="consistent_code">
                    {isZh
                      ? "一致性编号代称（可还原）"
                      : "Consistent Code (Reversible)"}
                  </option>
                  <option value="clear_column">
                    {isZh ? "整列清空（保留表头）" : "Clear Column"}
                  </option>
                  <option value="skip">{isZh ? "跳过不处理" : "Skip"}</option>
                </select>

                {siblingCount > 1 && (
                  <button
                    type="button"
                    disabled={disabled || excluded}
                    onClick={() =>
                      onSyncSchemaStrategy(
                        col.schema_signature,
                        col.col_index,
                        strategy,
                      )
                    }
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-50 px-2.5 py-1.5 text-[11px] font-medium text-indigo-700 hover:bg-indigo-100 dark:bg-indigo-950/60 dark:text-indigo-300"
                    title={
                      isZh
                        ? "将此策略同步到所有同表头结构的 Excel 文件"
                        : "Apply to all spreadsheets with identical headers"
                    }
                  >
                    <CopyCheck className="h-3.5 w-3.5" />
                    {isZh
                      ? `应用到同表头文件 (${siblingCount})`
                      : `Sync (${siblingCount})`}
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
