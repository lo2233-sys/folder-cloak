import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  ExternalLink,
  Moon,
  Play,
  RotateCcw,
  ScanSearch,
  Settings,
  Shield,
  Sun,
  X,
} from "lucide-react";
import { AutoPrivacyBar } from "./components/AutoPrivacyBar";
import { DropZone } from "./components/DropZone";
import { EntityReview } from "./components/EntityReview";
import { HistoryModal } from "./components/HistoryModal";
import { PreviewTable } from "./components/PreviewTable";
import { ProgressBar } from "./components/ProgressBar";
import { RestorePanel } from "./components/RestorePanel";
import { RuleEditor } from "./components/RuleEditor";
import { SettingsPanel } from "./components/SettingsPanel";
import { ColumnPreview } from "./components/ColumnPreview";
import {
  PRIVACY_TYPES,
  isExcluded,
  makeColumnKey,
  makeEntityKey,
  needsReview,
} from "./lib/privacy";
import { useSettings } from "./contexts/SettingsContext";
import { formatMsg } from "./i18n/translations";
import {
  buildTermHistoryIndex,
  loadHistory,
  recordReplacementRun,
  saveHistory,
  type HistoryMappingPair,
  type ReplacementHistoryRecord,
} from "./lib/history";
import {
  isTauriRuntime,
  openInFileManager,
  runEngineApply,
  runEngineScan,
  subscribeEngineEvents,
  subscribeOpenSettings,
} from "./lib/sidecar";
import type {
  ApplyResult,
  EngineWarning,
  PrivacyEntityType,
  ProgressEvent,
  ReplacementRule,
  ScanResult,
  TableColumnStrategy,
  TableColumnStrategyInput,
  TaskConfigPayload,
  TaskOptions,
} from "./types/engine";

const RULES_STORAGE_KEY = "folder-cloak-rules-v1";
const WHITELIST_STORAGE_KEY = "folder-cloak-whitelist-v1";

const OLD_EXAMPLE_RULES: ReplacementRule[] = [
  { id: "r1", find: "星辰科技有限公司", replace: "主体甲" },
  { id: "r2", find: "星辰科技", replace: "公司甲" },
  { id: "r3", find: "张三丰", replace: "人物A" },
];

const INITIAL_OPTIONS: TaskOptions = {
  rename_files: true,
  rename_dirs: true,
  replace_content: true,
  clear_metadata: true,
  case_sensitive: false,
  anonymous_mode: false,
};

function loadSavedRules(remember: boolean): ReplacementRule[] {
  if (!remember) return [];
  try {
    const raw = localStorage.getItem(RULES_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    // Early builds persisted their entire untouched demo as real user rules.
    if (
      Array.isArray(parsed) &&
      JSON.stringify(parsed) !== JSON.stringify(OLD_EXAMPLE_RULES)
    ) {
      return parsed;
    }
  } catch {
    // Keep the editor empty if the previous local settings cannot be read.
  }
  return [];
}

function loadSavedWhitelist(): string {
  try {
    return localStorage.getItem(WHITELIST_STORAGE_KEY) || "";
  } catch {
    return "";
  }
}

export default function App() {
  const { settings, t, isDark, locale, updateSettings } = useSettings();

  const [activeTab, setActiveTab] = useState<"mask" | "restore">("mask");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [sourceDir, setSourceDir] = useState("");
  const [outputDir, setOutputDir] = useState("");
  const [rules, setRules] = useState<ReplacementRule[]>(() =>
    loadSavedRules(settings.rememberRules),
  );
  const [options, setOptions] = useState<TaskOptions>(INITIAL_OPTIONS);

  const zh = locale === "zh-CN";
  const [autoDetect, setAutoDetect] = useState(true);
  const [autoDetectTypes, setAutoDetectTypes] = useState<PrivacyEntityType[]>(
    () => PRIVACY_TYPES.filter((type) => type !== "other"),
  );
  const [whitelistText, setWhitelistText] =
    useState<string>(loadSavedWhitelist);

  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<ProgressEvent | null>(null);
  const [liveWarnings, setLiveWarnings] = useState<EngineWarning[]>([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [lastScan, setLastScan] = useState<{
    data: ScanResult;
    signature: string;
  } | null>(null);
  const scanSignature = JSON.stringify([
    sourceDir,
    options,
    rules,
    autoDetect,
    autoDetectTypes,
    whitelistText,
    settings.anonymousFilePrefix,
    settings.anonymousDirPrefix,
    settings.scannedPdfMinChars,
  ]);
  const scanResult =
    lastScan?.signature === scanSignature ? lastScan.data : null;
  const reviewRef = useRef<HTMLDivElement>(null);
  const resultRef = useRef<HTMLElement>(null);
  const progressRef = useRef<HTMLDivElement>(null);
  const [excludedPaths, setExcludedPaths] = useState<Set<string>>(new Set());
  const [columnStrategies, setColumnStrategies] = useState<
    Record<string, TableColumnStrategy>
  >({});
  const [selectedEntityKeys, setSelectedEntityKeys] = useState<Set<string>>(
    new Set(),
  );
  const [customEntityMasks, setCustomEntityMasks] = useState<
    Record<string, string>
  >({});
  const [historyModalOpen, setHistoryModalOpen] = useState(false);
  const [historyRecords, setHistoryRecords] = useState<
    ReplacementHistoryRecord[]
  >(() => loadHistory());
  const [applyResult, setApplyResult] = useState<ApplyResult | null>(null);

  const termHistoryIndex = useMemo(
    () => buildTermHistoryIndex(historyRecords),
    [historyRecords],
  );

  const manualRules = useMemo(
    () => rules.filter((r) => r.find.trim()),
    [rules],
  );
  const entities = useMemo(() => {
    // Manual rules take priority. A disabled auto-rule must never appear to
    // cancel a manual rule for the same value.
    return (scanResult?.detected_entities ?? [])
      .filter((ent) =>
        (ent.variants ?? [ent.value]).some(
          (value) =>
            !manualRules.some((rule) =>
              (rule.case_sensitive ?? options.case_sensitive)
                ? rule.find === value
                : rule.find.toLowerCase() === value.toLowerCase(),
            ),
        ),
      )
      .sort(
        (a, b) =>
          Number(needsReview(a)) - Number(needsReview(b)) ||
          PRIVACY_TYPES.indexOf(a.entity_type) -
            PRIVACY_TYPES.indexOf(b.entity_type),
      );
  }, [scanResult, manualRules, options.case_sensitive]);
  const selectedCount = entities.filter((e) =>
    selectedEntityKeys.has(makeEntityKey(e)),
  ).length;
  const columnCount = (scanResult?.table_columns ?? []).filter(
    (c) =>
      !isExcluded(c.path, excludedPaths) &&
      (columnStrategies[makeColumnKey(c)] ?? c.default_strategy) !== "skip",
  ).length;
  const noReplacements =
    !manualRules.length &&
    !selectedCount &&
    !columnCount &&
    !options.anonymous_mode;
  const hasScope =
    options.rename_files || options.rename_dirs || options.replace_content;
  const nothingSelected =
    autoDetect &&
    !autoDetectTypes.length &&
    !manualRules.length &&
    !options.anonymous_mode;
  const scanDisabled =
    running ||
    !sourceDir.trim() ||
    nothingSelected ||
    (!hasScope && !options.clear_metadata);

  useEffect(() => {
    if (running || errorMessage)
      progressRef.current?.scrollIntoView({ block: "start" });
    else if (applyResult) resultRef.current?.scrollIntoView({ block: "start" });
    else if (scanResult) reviewRef.current?.scrollIntoView({ block: "start" });
  }, [scanResult, applyResult, running, errorMessage]);

  useEffect(() => {
    setApplyResult(null);
  }, [
    scanSignature,
    outputDir,
    selectedEntityKeys,
    customEntityMasks,
    columnStrategies,
    excludedPaths,
  ]);

  const activeScanValueSet = useMemo(() => {
    if (!scanResult?.detected_entities?.length) return undefined;
    return new Set(
      scanResult.detected_entities.map((e) => e.value.trim().toLowerCase()),
    );
  }, [scanResult]);

  // Persist custom rules, whitelist & replacement history locally
  useEffect(() => {
    try {
      if (settings.rememberRules) {
        if (
          !rules.length &&
          localStorage.getItem(RULES_STORAGE_KEY) ===
            JSON.stringify(OLD_EXAMPLE_RULES)
        )
          return;
        localStorage.setItem(RULES_STORAGE_KEY, JSON.stringify(rules));
      } else {
        localStorage.removeItem(RULES_STORAGE_KEY);
      }
    } catch {
      // Ignore storage errors
    }
  }, [rules, settings.rememberRules]);

  useEffect(() => {
    try {
      localStorage.setItem(WHITELIST_STORAGE_KEY, whitelistText);
    } catch {
      // Ignore storage errors
    }
  }, [whitelistText]);

  useEffect(() => {
    saveHistory(historyRecords);
  }, [historyRecords]);

  useEffect(() => {
    let unlisten: (() => void) | undefined;
    subscribeEngineEvents((evt) => {
      if (evt.type === "progress") {
        setProgress(evt);
      } else if (evt.type === "warning") {
        setLiveWarnings((prev) => [...prev, evt]);
      } else if (evt.type === "error") {
        setErrorMessage(evt.message);
      }
    }).then((fn) => {
      unlisten = fn;
    });

    return () => {
      if (unlisten) unlisten();
    };
  }, []);

  // Listen to native macOS/Windows menu 'Settings...' (Cmd+, / Ctrl+,) and keyboard shortcut
  useEffect(() => {
    let unlistenMenu: (() => void) | undefined;
    subscribeOpenSettings(() => setSettingsOpen(true)).then((fn) => {
      unlistenMenu = fn;
    });

    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === ",") {
        e.preventDefault();
        setSettingsOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setSettingsOpen(false);
        setHistoryModalOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      if (unlistenMenu) unlistenMenu();
    };
  }, []);

  const parseWhitelist = (): string[] =>
    whitelistText
      .split(/[\n,，;；]+/)
      .map((s) => s.trim())
      .filter(Boolean);

  const buildPayload = (includeSmartSelections: boolean): TaskConfigPayload => {
    const cleanSource = sourceDir.trim().replace(/[\\/]+$/, "");
    const suffix = settings.defaultOutputSuffix.trim() || "_masked";
    const resolvedOutput =
      outputDir.trim() ||
      (cleanSource && suffix !== "_masked"
        ? `${cleanSource}${suffix}`
        : undefined);

    const explicit = manualRules.map((r) => ({
      find: r.find,
      replace: r.replace,
      case_sensitive: r.case_sensitive,
    }));

    const currentWhitelist = parseWhitelist();
    const autoEntityRules: TaskConfigPayload["rules"] = [];
    if (includeSmartSelections && autoDetect && scanResult) {
      const existing = new Set<string>();
      for (const ent of entities) {
        const key = makeEntityKey(ent);
        if (!selectedEntityKeys.has(key)) continue;
        for (const value of ent.variants ?? [ent.value]) {
          if (
            existing.has(value) ||
            explicit.some((r) =>
              (r.case_sensitive ?? options.case_sensitive)
                ? r.find === value
                : r.find.toLowerCase() === value.toLowerCase(),
            )
          )
            continue;
          autoEntityRules.push({
            find: value,
            replace: customEntityMasks[key] ?? ent.suggested_mask,
            case_sensitive: false,
          });
          existing.add(value);
        }
      }
    }

    const tableStrategiesPayload: TableColumnStrategyInput[] = [];
    if (includeSmartSelections && autoDetect && scanResult?.table_columns) {
      for (const col of scanResult.table_columns) {
        if (isExcluded(col.path, excludedPaths)) continue;
        const key = makeColumnKey(col);
        const strategy = columnStrategies[key] ?? col.default_strategy;
        tableStrategiesPayload.push({
          path: col.path,
          sheet: col.sheet,
          col_index: col.col_index,
          entity_type: col.entity_type,
          strategy,
          row_start: col.row_start,
          row_end: col.row_end,
        });
      }
    }

    return {
      source_dir: cleanSource,
      source_revision: includeSmartSelections
        ? scanResult?.source_revision
        : undefined,
      output_dir: resolvedOutput,
      rules: [...explicit, ...autoEntityRules],
      options: {
        ...options,
        anonymous_file_prefix: settings.anonymousFilePrefix || "File_",
        anonymous_dir_prefix: settings.anonymousDirPrefix || "Dir_",
        scanned_pdf_min_chars: settings.scannedPdfMinChars,
        pdf_redact_fallback: settings.pdfRedactFallback || "***",
        auto_detect: !includeSmartSelections && autoDetect,
        auto_detect_types: autoDetectTypes,
        whitelist: currentWhitelist,
      },
      exclude_paths: Array.from(excludedPaths),
      table_column_strategies: tableStrategiesPayload,
    };
  };

  const resetRunState = () => {
    setErrorMessage(null);
    setProgress(null);
    setLiveWarnings([]);
  };

  const handleScan = async () => {
    if (scanDisabled) return;
    resetRunState();
    setApplyResult(null);
    setRunning(true);
    try {
      const res = await runEngineScan({
        ...buildPayload(false),
        exclude_paths: [],
      });
      // Only retain decisions about values which still occur in the same folder.
      const oldKeys = new Set(
        lastScan?.data.detected_entities?.map(makeEntityKey),
      );
      const checked = new Set<string>();
      const masks: Record<string, string> = {};
      for (const ent of res.detected_entities ?? []) {
        const key = makeEntityKey(ent);
        if (oldKeys.has(key) ? selectedEntityKeys.has(key) : !needsReview(ent))
          checked.add(key);
        if (customEntityMasks[key] !== undefined)
          masks[key] = customEntityMasks[key];
      }
      const strategies: Record<string, TableColumnStrategy> = {};
      for (const col of res.table_columns ?? []) {
        const key = makeColumnKey(col);
        const old = lastScan?.data.table_columns?.find(
          (c) => makeColumnKey(c) === key,
        );
        strategies[key] =
          old?.schema_signature === col.schema_signature &&
          old?.entity_type === col.entity_type
            ? (columnStrategies[key] ?? col.default_strategy)
            : col.default_strategy;
      }
      const paths = new Set([...res.dirs, ...res.files].map((f) => f.path));
      setExcludedPaths(
        new Set([...excludedPaths].filter((path) => paths.has(path))),
      );
      setLastScan({ data: res, signature: scanSignature });
      setCustomEntityMasks(masks);
      setColumnStrategies(strategies);
      setSelectedEntityKeys(checked);
    } catch (err) {
      setLastScan(null);
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
    }
  };

  const handleApply = async () => {
    if (!scanResult || running) return;
    resetRunState();
    setApplyResult(null);
    setRunning(true);
    try {
      const payload = buildPayload(true);
      const res = await runEngineApply(payload);
      const warnings = [...(res.warnings ?? [])];
      for (const w of scanResult.warnings) {
        if (
          ![
            "detection_incomplete",
            "document_scan_error",
            "image_ocr_unavailable",
            "pdf_suspected_scan",
            "pdf_choice_review",
            "pdf_field_review",
          ].includes(w.code) &&
          !w.code.startsWith("pdf_ocr_")
        )
          continue;
        if (w.path && isExcluded(w.path, excludedPaths)) continue;
        if (
          !warnings.some(
            (item) =>
              item.path === w.path &&
              item.code === w.code &&
              item.page === w.page,
          )
        ) {
          warnings.push(w);
        }
      }
      const changed = (value: string) =>
        (res.stats.content_hits_by_rule[value] ?? 0) > 0 ||
        (res.stats.name_hits_by_rule[value] ?? 0) > 0;
      const missed = payload.rules
        .slice(manualRules.length)
        .filter((rule) => !changed(rule.find));
      if (missed.length) {
        warnings.push({
          code: "reviewed_terms_not_found",
          message: zh
            ? `有 ${missed.length} 个已选词未实际替换。请核对跳过的文件、重叠规则和图片识别结果。`
            : `${missed.length} selected terms were not replaced. Check skipped files, overlapping rules and OCR results.`,
        });
      }
      setApplyResult({
        ...res,
        warnings,
        stats: { ...res.stats, total_warnings: warnings.length },
      });

      // Auto-record applied replacement pairs into local history
      const entityTypeByVal = new Map<string, PrivacyEntityType>();
      for (const ent of scanResult?.detected_entities ?? []) {
        entityTypeByVal.set(ent.value.trim().toLowerCase(), ent.entity_type);
      }
      const appliedPairs: HistoryMappingPair[] = payload.rules
        .filter((r) => r.find.trim().length > 0 && changed(r.find))
        .map((r) => ({
          find: r.find.trim(),
          replace: r.replace,
          entity_type: entityTypeByVal.get(r.find.trim().toLowerCase()),
        }));
      if (appliedPairs.length > 0) {
        setHistoryRecords((prev) =>
          recordReplacementRun(prev, {
            sourceDir: payload.source_dir,
            pairs: appliedPairs,
          }),
        );
      }

      if (settings.autoOpenOutput) {
        openInFileManager(res.output_dir).catch(() => {});
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      if (message.includes("原文件夹在扫描后发生变化")) {
        setLastScan((prev) => prev && { ...prev, signature: "" });
      }
      setErrorMessage(message);
    } finally {
      setRunning(false);
    }
  };

  const handleApplyHistoryRecord = (
    record: ReplacementHistoryRecord,
    mode: "align_and_merge" | "replace_rules",
  ) => {
    const pairMap = new Map<string, HistoryMappingPair>();
    for (const p of record.pairs) {
      pairMap.set(p.find.trim().toLowerCase(), p);
    }

    // 1. Align matching auto-detected entities in current scan & auto-check them
    const matchedInScan = new Set(
      (scanResult?.detected_entities ?? [])
        .map((ent) => ent.value.trim().toLowerCase())
        .filter((value) => pairMap.has(value)),
    );
    if (scanResult?.detected_entities?.length) {
      setCustomEntityMasks((prev) => {
        const next = { ...prev };
        for (const ent of scanResult.detected_entities ?? []) {
          const keyLower = ent.value.trim().toLowerCase();
          const hit = pairMap.get(keyLower);
          if (hit) {
            next[makeEntityKey(ent)] = hit.replace;
          }
        }
        return next;
      });
      setSelectedEntityKeys((prev) => {
        const next = new Set(prev);
        for (const ent of scanResult.detected_entities ?? []) {
          const keyLower = ent.value.trim().toLowerCase();
          if (pairMap.has(keyLower)) {
            next.add(makeEntityKey(ent));
          }
        }
        return next;
      });
    }

    // 2. Update or replace manual rules
    if (mode === "replace_rules") {
      setRules(
        record.pairs.map((p, idx) => ({
          id: `hist-${Date.now()}-${idx}`,
          find: p.find,
          replace: p.replace,
        })),
      );
    } else {
      setRules((prev) => {
        const updated = prev.map((r) => {
          const hit = pairMap.get(r.find.trim().toLowerCase());
          return hit ? { ...r, replace: hit.replace } : r;
        });
        const existingLower = new Set(
          updated.map((r) => r.find.trim().toLowerCase()),
        );
        const toAppend: ReplacementRule[] = [];
        for (const [idx, p] of record.pairs.entries()) {
          const keyLower = p.find.trim().toLowerCase();
          if (!existingLower.has(keyLower) && !matchedInScan.has(keyLower)) {
            toAppend.push({
              id: `hist-${Date.now()}-${idx}`,
              find: p.find,
              replace: p.replace,
            });
            existingLower.add(keyLower);
          }
        }
        return [...updated, ...toAppend];
      });
    }
  };

  const handleToggleExclude = (relPath: string) => {
    setExcludedPaths((prev) => {
      const next = new Set(prev);
      if (next.has(relPath)) next.delete(relPath);
      else next.add(relPath);
      return next;
    });
  };

  const handleTogglePrivacyType = (typeKey: PrivacyEntityType) => {
    setAutoDetectTypes((prev) =>
      prev.includes(typeKey)
        ? prev.filter((tItem) => tItem !== typeKey)
        : [...prev, typeKey],
    );
  };

  const handleSyncSchemaStrategy = (
    schemaSig: string,
    colIndex: number,
    strategy: TableColumnStrategy,
  ) => {
    if (!scanResult?.table_columns) return;
    setColumnStrategies((prev) => {
      const next = { ...prev };
      for (const col of scanResult.table_columns ?? []) {
        if (col.schema_signature === schemaSig && col.col_index === colIndex) {
          next[makeColumnKey(col)] = strategy;
        }
      }
      return next;
    });
  };

  const handleSelect = (keys: string[], checked: boolean) => {
    setSelectedEntityKeys((prev) => {
      const next = new Set(prev);
      for (const key of keys) {
        if (checked) next.add(key);
        else next.delete(key);
      }
      return next;
    });
  };

  function actionHint() {
    if (!sourceDir.trim())
      return zh
        ? "全程离线处理，原件保持不变"
        : "Everything stays on this device";
    if (nothingSelected)
      return zh
        ? "请选择识别类型，或添加手动规则"
        : "Choose a type or add a rule";
    if (!options.replace_content)
      return zh
        ? "未开启正文替换，文档和图片中的内容会保留"
        : "Document contents will be kept";
    if (!scanResult) {
      if (!lastScan) return t.actionBarHint;
      return zh
        ? "范围或规则有变化，请重新扫描"
        : "Settings changed. Scan again.";
    }
    if (noReplacements)
      return zh ? "当前未选择任何替换内容" : "No replacements selected";
    const parts = [
      zh
        ? `已选 ${selectedCount} / ${entities.length} 项`
        : `${selectedCount} / ${entities.length} selected`,
    ];
    if (columnCount)
      parts.push(zh ? `${columnCount} 列` : `${columnCount} columns`);
    if (manualRules.length)
      parts.push(
        zh
          ? `${manualRules.length} 条手动规则`
          : `${manualRules.length} manual rules`,
      );
    if (excludedPaths.size)
      parts.push(
        zh
          ? `${excludedPaths.size} 个路径将原样复制`
          : `${excludedPaths.size} paths copied unchanged`,
      );
    return parts.join(" · ");
  }

  const toggleQuickTheme = () => {
    updateSettings({ theme: isDark ? "light" : "dark" });
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-5 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/90 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-6 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-slate-900 dark:text-slate-100">
                Folder Cloak
              </h1>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                {t.appSubtitle}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <nav className="flex rounded-xl bg-slate-100 p-1 text-xs font-medium dark:bg-slate-800">
              <button
                type="button"
                onClick={() => setActiveTab("mask")}
                className={`rounded-lg px-3 py-1.5 transition ${
                  activeTab === "mask"
                    ? "bg-white text-indigo-700 shadow-2xs dark:bg-slate-900 dark:text-indigo-300"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                {t.tabMask}
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("restore")}
                className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 transition ${
                  activeTab === "restore"
                    ? "bg-white text-indigo-700 shadow-2xs dark:bg-slate-900 dark:text-indigo-300"
                    : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
                }`}
              >
                <RotateCcw className="h-3.5 w-3.5" />
                {t.tabRestore}
              </button>
            </nav>

            <button
              type="button"
              disabled={running}
              onClick={() => setHistoryModalOpen(true)}
              title={
                locale === "zh-CN" ? "历史替换记录" : "Replacement History"
              }
              className="relative flex h-8 items-center justify-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
            >
              <Clock className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
              <span className="hidden sm:inline">
                {locale === "zh-CN" ? "历史" : "History"}
              </span>
              {historyRecords.length > 0 && (
                <span className="rounded-full bg-amber-100 px-1.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                  {historyRecords.length}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              title={`${t.tabSettings} (${navigator.platform.toLowerCase().includes("mac") ? "⌘," : "Ctrl+,"})`}
              className="flex h-8 w-8 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
            >
              <Settings className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={toggleQuickTheme}
              title={isDark ? t.themeLight : t.themeDark}
              className="flex h-8 w-8 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
            >
              {isDark ? (
                <Sun className="h-4 w-4 text-amber-400" />
              ) : (
                <Moon className="h-4 w-4 text-indigo-600" />
              )}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto mt-4 max-w-5xl space-y-4 px-5">
        {!isTauriRuntime() && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300">
            {t.browserPreviewBanner}
          </div>
        )}

        <div ref={progressRef} className="scroll-mt-20 empty:hidden">
          {errorMessage && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
              <span className="break-all">{errorMessage}</span>
            </div>
          )}

          {(running || activeTab === "restore") && (
            <ProgressBar
              running={running}
              progress={progress}
              warnings={liveWarnings}
            />
          )}
        </div>

        {activeTab === "mask" && (
          <>
            <DropZone
              sourceDir={sourceDir}
              outputDir={outputDir}
              disabled={running}
              onSourceChange={(p) => {
                setSourceDir(p);
                setLastScan(null);
                resetRunState();
                setApplyResult(null);
                setExcludedPaths(new Set());
                setColumnStrategies({});
                setSelectedEntityKeys(new Set());
                setCustomEntityMasks({});
              }}
              onOutputChange={setOutputDir}
              onError={setErrorMessage}
            />

            <AutoPrivacyBar
              enabled={autoDetect}
              selectedTypes={autoDetectTypes}
              whitelistText={whitelistText}
              disabled={running}
              onToggleEnabled={setAutoDetect}
              onToggleType={handleTogglePrivacyType}
              onWhitelistChange={setWhitelistText}
            />

            <RuleEditor
              rules={rules}
              options={options}
              disabled={running}
              historyCount={historyRecords.length}
              termHistoryIndex={termHistoryIndex}
              historyRecords={historyRecords}
              onRulesChange={setRules}
              onOptionsChange={setOptions}
              onOpenHistory={() => setHistoryModalOpen(true)}
              onApplyHistoryRecord={handleApplyHistoryRecord}
              onError={setErrorMessage}
            />

            {scanResult && (
              <div ref={reviewRef} className="scroll-mt-20 space-y-4">
                <EntityReview
                  key={scanResult.source_dir}
                  entities={entities}
                  selected={selectedEntityKeys}
                  masks={customEntityMasks}
                  history={historyRecords}
                  terms={termHistoryIndex}
                  disabled={running}
                  onSelect={handleSelect}
                  onMask={(key, mask) =>
                    setCustomEntityMasks((prev) => {
                      const next = { ...prev };
                      if (mask === undefined) delete next[key];
                      else next[key] = mask;
                      return next;
                    })
                  }
                  onHistory={handleApplyHistoryRecord}
                />
                <ColumnPreview
                  tableColumns={scanResult.table_columns ?? []}
                  columnStrategies={columnStrategies}
                  excludedPaths={excludedPaths}
                  disabled={running}
                  onChangeColumnStrategy={(colKey, st) =>
                    setColumnStrategies((prev) => ({ ...prev, [colKey]: st }))
                  }
                  onSyncSchemaStrategy={handleSyncSchemaStrategy}
                />

                <PreviewTable
                  scanResult={scanResult}
                  excludedPaths={excludedPaths}
                  disabled={running}
                  onToggleExclude={handleToggleExclude}
                />
              </div>
            )}

            {applyResult &&
              (() => {
                const preShareWarnings = (applyResult.warnings ?? []).filter(
                  (w) => w.code !== "legacy_office_converted",
                );
                const hasReviewIssues = preShareWarnings.length > 0;
                return (
                  <section
                    ref={resultRef}
                    className={`scroll-mt-20 space-y-3 rounded-2xl border p-5 text-xs ${
                      hasReviewIssues
                        ? "border-amber-200 bg-amber-50/60 text-amber-950 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
                        : "border-emerald-200 bg-emerald-50/70 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="flex min-w-0 items-start gap-2.5 break-all">
                        {hasReviewIssues ? (
                          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600 dark:text-amber-400" />
                        ) : (
                          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                        )}
                        <div>
                          <p
                            className={`text-sm font-semibold ${
                              hasReviewIssues
                                ? "text-amber-950 dark:text-amber-100"
                                : "text-emerald-950 dark:text-emerald-100"
                            }`}
                          >
                            {t.applyDoneTitle}
                          </p>
                          <p
                            className={`mt-1 ${
                              hasReviewIssues
                                ? "text-amber-800 dark:text-amber-300"
                                : "text-emerald-800 dark:text-emerald-300"
                            }`}
                          >
                            {formatMsg(t.applyDoneStats, {
                              processed: applyResult.stats.files_processed,
                              modified: applyResult.stats.files_modified,
                              meta: applyResult.stats.metadata_cleared,
                              renamed: applyResult.stats.items_renamed,
                            })}
                            {(applyResult.stats.table_cells_masked ?? 0) > 0
                              ? formatMsg(t.tableCellsMaskedStat, {
                                  count:
                                    applyResult.stats.table_cells_masked?.toLocaleString() ??
                                    0,
                                })
                              : ""}
                          </p>
                          <p
                            className={`mt-1.5 font-mono text-[11px] ${
                              hasReviewIssues
                                ? "font-semibold text-amber-800 dark:text-amber-300"
                                : "text-emerald-700 dark:text-emerald-400"
                            }`}
                          >
                            {hasReviewIssues
                              ? t.outputNeedsReviewLabel
                              : t.outputShareReadyLabel}
                            {applyResult.output_dir}
                          </p>
                          <p
                            className={`mt-0.5 font-mono text-[11px] ${
                              hasReviewIssues
                                ? "text-amber-700 dark:text-amber-400"
                                : "text-emerald-700 dark:text-emerald-400"
                            }`}
                          >
                            {t.mapFileLabel}
                            {applyResult.map_path}
                            {t.mapOutsideNote}
                          </p>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          openInFileManager(applyResult.output_dir)
                        }
                        className={`inline-flex items-center gap-1.5 rounded-xl bg-white px-3.5 py-2 font-semibold shadow-2xs ${
                          hasReviewIssues
                            ? "text-amber-800 hover:bg-amber-100 dark:bg-amber-900 dark:text-amber-100 dark:hover:bg-amber-800"
                            : "text-emerald-700 hover:bg-emerald-100 dark:bg-emerald-900 dark:text-emerald-100 dark:hover:bg-emerald-800"
                        }`}
                      >
                        {t.openOutputDir}
                        <ExternalLink className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    {preShareWarnings.length > 0 && (
                      <div className="rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-amber-900 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-200">
                        <div className="flex items-center gap-1.5 font-semibold text-amber-950 dark:text-amber-100">
                          <AlertCircle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
                          {formatMsg(t.preShareReviewTitle, {
                            count: preShareWarnings.length,
                          })}
                        </div>
                        <ul className="mt-2 max-h-36 list-disc space-y-1 overflow-y-auto pl-5 text-[11px] text-amber-800 dark:text-amber-300">
                          {preShareWarnings.map((w, idx) => (
                            <li key={`${w.code}-${idx}`} className="break-all">
                              {w.path ? (
                                <span className="font-mono font-medium">
                                  {w.path}:{" "}
                                </span>
                              ) : null}
                              {w.message}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </section>
                );
              })()}

            <div className="sticky bottom-0 z-[2] -mx-1 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50/95 px-1 py-4 backdrop-blur dark:border-slate-800 dark:bg-slate-950/95">
              <p
                role="status"
                className="min-w-0 flex-1 text-xs leading-5 text-slate-600 dark:text-slate-300"
              >
                {running ? progress?.message || t.stageInit : actionHint()}
                {!running && !!scanResult?.warnings.length && (
                  <span className="ml-2 font-medium text-amber-700 dark:text-amber-300">
                    {zh
                      ? `${scanResult.warnings.length} 处需核对`
                      : `${scanResult.warnings.length} warnings`}
                  </span>
                )}
              </p>
              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  disabled={scanDisabled}
                  onClick={handleScan}
                  className={`inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${
                    scanResult
                      ? "border border-slate-300 bg-white text-slate-700 hover:border-indigo-400 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                      : "bg-indigo-600 text-white hover:bg-indigo-700"
                  }`}
                >
                  <ScanSearch className="h-4 w-4" />
                  {scanResult ? (zh ? "重新扫描" : "Rescan") : t.btnDryRun}
                </button>
                {scanResult && (
                  <button
                    type="button"
                    disabled={running}
                    onClick={handleApply}
                    className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Play className="h-3.5 w-3.5 fill-current" />
                    {noReplacements
                      ? zh
                        ? "生成副本"
                        : "Create copy"
                      : t.btnApply}
                  </button>
                )}
              </div>
            </div>
          </>
        )}

        {activeTab === "restore" && (
          <RestorePanel
            running={running}
            onStartTask={() => {
              resetRunState();
              setRunning(true);
            }}
            onFinishTask={() => setRunning(false)}
            onError={setErrorMessage}
          />
        )}
      </main>

      {/* Native-style Settings Modal (opened via Cmd+, / Ctrl+, / Menu Bar / Gear Icon) */}
      {settingsOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs"
          onClick={() => setSettingsOpen(false)}
        >
          <div
            className="relative max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-200 bg-slate-50 p-6 shadow-2xl dark:border-slate-800 dark:bg-slate-950"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => setSettingsOpen(false)}
              className="absolute top-4 right-4 flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-200/70 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
              aria-label="Close"
            >
              <X className="h-4 w-4" />
            </button>
            <SettingsPanel />
          </div>
        </div>
      )}

      {/* Local Replacement History Modal */}
      <HistoryModal
        open={historyModalOpen}
        records={historyRecords}
        activeScanValues={activeScanValueSet}
        disabled={running}
        onClose={() => setHistoryModalOpen(false)}
        onApplyRecord={handleApplyHistoryRecord}
        onRenameRecord={(id, newLabel) =>
          setHistoryRecords((prev) =>
            prev.map((r) => (r.id === id ? { ...r, label: newLabel } : r)),
          )
        }
        onDeleteRecord={(id) =>
          setHistoryRecords((prev) => prev.filter((r) => r.id !== id))
        }
        onClearAll={() => setHistoryRecords([])}
      />
    </div>
  );
}
