import { Clock, CopyCheck, FileSearch, SlidersHorizontal, Table2 } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import {
  formatHistoryTime,
  type ReplacementHistoryRecord,
} from "../lib/history";
import type {
  DetectedEntityItem,
  PrivacyEntityType,
  TableColumnProfile,
  TableColumnStrategy,
} from "../types/engine";

interface SmartPreviewPanelProps {
  tableColumns: TableColumnProfile[];
  columnStrategies: Record<string, TableColumnStrategy>;
  detectedEntities: DetectedEntityItem[];
  selectedEntityKeys: Set<string>;
  customEntityMasks?: Record<string, string>;
  historyRecords?: ReplacementHistoryRecord[];
  disabled?: boolean;
  onChangeColumnStrategy: (colKey: string, strategy: TableColumnStrategy) => void;
  onSyncSchemaStrategy: (
    schemaSignature: string,
    colIndex: number,
    strategy: TableColumnStrategy,
  ) => void;
  onToggleEntity: (key: string) => void;
  onToggleEntityGroup: (entityType: PrivacyEntityType, selectAll: boolean) => void;
  onOpenEntityModal?: () => void;
  onApplyHistoryRecord?: (
    record: ReplacementHistoryRecord,
    mode: "align_and_merge" | "replace_rules",
  ) => void;
}

export function makeColumnKey(col: TableColumnProfile): string {
  return `${col.path}::${col.sheet}::${col.col_index}::${col.row_start ?? 2}`;
}

export function makeEntityKey(ent: DetectedEntityItem): string {
  return `${ent.entity_type}::${ent.value}`;
}

const TYPE_BADGE: Record<PrivacyEntityType, { zh: string; en: string }> = {
  id_number: { zh: "证件号", en: "ID" },
  phone: { zh: "手机号", en: "Phone" },
  bank_card: { zh: "银行卡/IBAN", en: "Card" },
  email: { zh: "邮箱", en: "Email" },
  person: { zh: "姓名", en: "Name" },
  org: { zh: "机构/公司", en: "Org" },
  address: { zh: "地址", en: "Address" },
  other: { zh: "其他（站点/点位/项目·默认不勾选）", en: "Other (Sites / Projects · Opt-in)" },
};

export function SmartPreviewPanel({
  tableColumns,
  columnStrategies,
  detectedEntities,
  selectedEntityKeys,
  customEntityMasks,
  historyRecords = [],
  disabled,
  onChangeColumnStrategy,
  onSyncSchemaStrategy,
  onToggleEntity,
  onToggleEntityGroup,
  onOpenEntityModal,
  onApplyHistoryRecord,
}: SmartPreviewPanelProps) {
  const { locale } = useSettings();
  const isZh = locale === "zh-CN";

  if (tableColumns.length === 0 && detectedEntities.length === 0) {
    return null;
  }

  // Count how many files share each schema_signature for 1-click sync
  const schemaFileCounts: Record<string, Set<string>> = {};
  for (const col of tableColumns) {
    if (!schemaFileCounts[col.schema_signature]) {
      schemaFileCounts[col.schema_signature] = new Set();
    }
    schemaFileCounts[col.schema_signature].add(col.path);
  }

  // Group detected entities by type
  const groupedEntities: Partial<Record<PrivacyEntityType, DetectedEntityItem[]>> =
    {};
  for (const ent of detectedEntities) {
    if (!groupedEntities[ent.entity_type]) {
      groupedEntities[ent.entity_type] = [];
    }
    groupedEntities[ent.entity_type]!.push(ent);
  }

  return (
    <div className="space-y-4">
      {/* Zone A: Large Table Sensitive Columns (collapsed 1 row per column) */}
      {tableColumns.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-100">
              <Table2 className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              {isZh
                ? `区域 A · 大表格敏感列（按列汇总，共 ${tableColumns.length} 列）`
                : `Zone A · Sensitive Table Columns (${tableColumns.length} columns)`}
            </h2>
            <span className="text-[11px] text-slate-500 dark:text-slate-400">
              {isZh
                ? "仅在表格列内原地脱敏，严格隔离不误杀 Word/PPT 正文"
                : "Scoped strictly to table columns — never corrupts Word/PPT prose"}
            </span>
          </div>

          <div className="space-y-2.5">
            {tableColumns.map((col) => {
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
                        {isZh
                          ? TYPE_BADGE[col.entity_type].zh
                          : TYPE_BADGE[col.entity_type].en}
                      </span>
                      <span className="font-semibold text-slate-800 dark:text-slate-100">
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
                      disabled={disabled}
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
                        {isZh ? "保留格式局部打码（推荐）" : "Partial Mask (Default)"}
                      </option>
                      <option value="consistent_code">
                        {isZh
                          ? "一致性编号代称（可还原）"
                          : "Consistent Code (Reversible)"}
                      </option>
                      <option value="clear_column">
                        {isZh ? "整列清空（保留表头）" : "Clear Column"}
                      </option>
                      <option value="skip">
                        {isZh ? "跳过不处理" : "Skip"}
                      </option>
                    </select>

                    {siblingCount > 1 && (
                      <button
                        type="button"
                        disabled={disabled}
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
                          ? `同步同构表 (${siblingCount})`
                          : `Sync (${siblingCount})`}
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Zone B: Deduplicated Document & Remarks Entities */}
      {detectedEntities.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-100">
              <FileSearch className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              {isZh
                ? `区域 B · 文档与备注自动识别的隐私实体（去重共 ${detectedEntities.length} 项）`
                : `Zone B · Auto-Detected Document Entities (${detectedEntities.length} unique)`}
            </h2>
            <div className="flex flex-wrap items-center gap-2">
              {historyRecords.length > 0 && onApplyHistoryRecord && (
                <div className="inline-flex items-center gap-1">
                  <Clock className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                  <select
                    disabled={disabled}
                    defaultValue=""
                    onChange={(e) => {
                      const rec = historyRecords.find(
                        (r) => r.id === e.target.value,
                      );
                      if (rec) {
                        onApplyHistoryRecord(rec, "align_and_merge");
                      }
                      e.target.value = "";
                    }}
                    className="max-w-[200px] rounded-lg border border-amber-200 bg-amber-50/80 px-2 py-1 text-[11px] font-medium text-amber-900 outline-none focus:border-amber-500 dark:border-amber-900 dark:bg-amber-950/60 dark:text-amber-200"
                  >
                    <option value="">
                      {isZh ? "套用历史方案..." : "Apply history batch..."}
                    </option>
                    {historyRecords.map((rec) => {
                      const entSet = new Set(
                        detectedEntities.map((de) =>
                          de.value.trim().toLowerCase(),
                        ),
                      );
                      const hits = rec.pairs.filter((p) =>
                        entSet.has(p.find.trim().toLowerCase()),
                      ).length;
                      return (
                        <option key={rec.id} value={rec.id}>
                          {rec.label} ({formatHistoryTime(rec.timestamp, isZh)}
                          {hits > 0
                            ? isZh
                              ? ` · 命中${hits}`
                              : ` · ${hits} hits`
                            : ""}
                          )
                        </option>
                      );
                    })}
                  </select>
                </div>
              )}
              {onOpenEntityModal && (
                <button
                  type="button"
                  disabled={disabled}
                  onClick={onOpenEntityModal}
                  className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300"
                >
                  <SlidersHorizontal className="h-3 w-3" />
                  {isZh ? "分类查看 / 自定义替换词" : "Customize Replacements"}
                </button>
              )}
            </div>
          </div>

          <div className="space-y-3">
            {(
              Object.entries(groupedEntities) as Array<
                [PrivacyEntityType, DetectedEntityItem[]]
              >
            ).map(([etype, items]) => {
              const allChecked = items.every((it) =>
                selectedEntityKeys.has(makeEntityKey(it)),
              );
              return (
                <div
                  key={etype}
                  className="rounded-xl border border-slate-200 p-3 dark:border-slate-700"
                >
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                      {isZh ? TYPE_BADGE[etype].zh : TYPE_BADGE[etype].en} (
                      {items.length})
                    </span>
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() => onToggleEntityGroup(etype, !allChecked)}
                      className="text-[11px] font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                    >
                      {allChecked
                        ? isZh
                          ? "取消本组全选"
                          : "Unselect group"
                        : isZh
                          ? "全选本组"
                          : "Select all"}
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {items.map((ent) => {
                      const eKey = makeEntityKey(ent);
                      const checked = selectedEntityKeys.has(eKey);
                      const isCustom = customEntityMasks?.[eKey] !== undefined;
                      const displayMask = isCustom
                        ? customEntityMasks![eKey]
                        : ent.suggested_mask;
                      return (
                        <label
                          key={eKey}
                          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs transition ${
                            checked
                              ? "border-indigo-300 bg-indigo-50/70 text-slate-800 dark:border-indigo-700 dark:bg-indigo-950/50 dark:text-slate-100"
                              : "border-slate-200 bg-slate-50 text-slate-400 line-through dark:border-slate-700 dark:bg-slate-800"
                          }`}
                        >
                          <input
                            type="checkbox"
                            disabled={disabled}
                            checked={checked}
                            onChange={() => onToggleEntity(eKey)}
                            className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                          />
                          <span className="font-mono">{ent.value}</span>
                          <span
                            className={`text-[10px] ${
                              isCustom
                                ? "font-semibold text-violet-700 dark:text-violet-300"
                                : "text-indigo-600 dark:text-indigo-400"
                            }`}
                          >
                            → {displayMask}
                          </span>
                          <span className="rounded bg-white/80 px-1 text-[10px] text-slate-500 dark:bg-slate-900">
                            {ent.country} · ×{ent.count}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
