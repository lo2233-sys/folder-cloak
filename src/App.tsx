import { useEffect, useMemo, useState } from "react";
import {
  CircleAlert,
  History,
  CopyCheck,
  Moon,
  ScanSearch,
  Settings2,
  ShieldCheck,
  Sun,
  X,
  Plus,
  ChevronRight,
  RefreshCw,
  Files,
} from "lucide-react";
import { RunSummary, Warnings } from "./components/RunSummary";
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
    rules.filter((r) => r.find.trim()),
    autoDetect,
    autoDetectTypes,
    whitelistText,
    settings.anonymousFilePrefix,
    settings.anonymousDirPrefix,
    settings.scannedPdfMinChars,
  ]);
  const scanResult =
    lastScan?.signature === scanSignature ? lastScan.data : null;
  const [showReview, setShowReview] = useState(false);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [scopeOpen, setScopeOpen] = useState(false);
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
  const entities = useMemo(
    () =>
      [...(scanResult?.detected_entities ?? [])].sort(
        (a, b) =>
          Number(needsReview(a)) - Number(needsReview(b)) ||
          PRIVACY_TYPES.indexOf(a.entity_type) -
            PRIVACY_TYPES.indexOf(b.entity_type) ||
          Number(!a.locations.some((l) => l.page)) -
            Number(!b.locations.some((l) => l.page)),
      ),
    [scanResult],
  );
  const selectedCount = entities.filter((e) =>
    selectedEntityKeys.has(makeEntityKey(e)),
  ).length;
  const columnCount = (scanResult?.table_columns ?? []).filter(
    (c) =>
      !isExcluded(c.path, excludedPaths) &&
      (columnStrategies[makeColumnKey(c)] ?? c.default_strategy) !== "skip",
  ).length;
  const noReplacements =
    !manualRules.some((_, i) => !entities.some((e) => e.manual_index === i)) &&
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
        setRulesOpen(false);
        setScopeOpen(false);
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
    const currentWhitelist = parseWhitelist();
    const review = includeSmartSelections && !!scanResult;
    const explicit: TaskConfigPayload["rules"] = [];
    for (const [i, rule] of manualRules.entries()) {
      const item = review
        ? entities.find((ent) => ent.manual_index === i)
        : undefined;
      const key = item && makeEntityKey(item);
      if (key && !selectedEntityKeys.has(key)) continue;
      explicit.push({
        find: rule.find,
        replace: key ? (customEntityMasks[key] ?? rule.replace) : rule.replace,
        case_sensitive: rule.case_sensitive ?? options.case_sensitive,
      });
    }
    const autoEntityRules: TaskConfigPayload["rules"] = [];
    if (review) {
      const existing = new Set(explicit.map((r) => r.find));
      for (const ent of entities) {
        const key = makeEntityKey(ent);
        if (!selectedEntityKeys.has(key)) continue;
        for (const value of ent.variants ?? [ent.value]) {
          if (existing.has(value)) continue;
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
      output_dir: outputDir.trim() || undefined,
      output_suffix: suffix,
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
      setShowReview(true);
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
        .filter(
          (rule) => !manualRules.some((manual) => manual.find === rule.find),
        )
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

  const reviewing = !!scanResult && showReview;
  const warningCount = (scanResult?.warnings ?? []).filter(
    (w) => w.code !== "legacy_office_will_convert",
  ).length;
  const onSourceChange = (path: string) => {
    setSourceDir(path);
    setLastScan(null);
    setShowReview(false);
    resetRunState();
    setApplyResult(null);
    setExcludedPaths(new Set());
    setColumnStrategies({});
    setSelectedEntityKeys(new Set());
    setCustomEntityMasks({});
  };
  const openRules = () => {
    if (!rules.length) setRules([{ id: "draft", find: "", replace: "" }]);
    setRulesOpen(true);
  };
  const scopeControls = [
    ["rename_files", t.optRenameFiles],
    ["rename_dirs", t.optRenameDirs],
    ["replace_content", t.optReplaceContent],
    ["clear_metadata", t.optClearMetadata],
    ["case_sensitive", t.optCaseSensitive],
    ["anonymous_mode", t.optAnonymousMode],
  ] as const;
  const warningSummary = zh
    ? warningCount + " 处需核对"
    : warningCount + " to check";
  const choices = entities
    .filter(needsReview)
    .filter((e) => !selectedEntityKeys.has(makeEntityKey(e))).length;
  return (
    <div className="cloak">
      <header className="app-header">
        <div className="brand">
          <img
            src={new URL("../docs/app-icon.png", import.meta.url).href}
            alt=""
          />
          Folder Cloak
        </div>
        <nav>
          <button
            disabled={running}
            aria-pressed={activeTab === "mask"}
            onClick={() => setActiveTab("mask")}
          >
            {zh ? "文件脱敏" : t.tabMask}
          </button>
          <button
            disabled={running}
            aria-pressed={activeTab === "restore"}
            onClick={() => setActiveTab("restore")}
          >
            {t.tabRestore}
          </button>
        </nav>
        <div className="nav-tools push">
          <button
            className="text-button"
            disabled={running}
            onClick={() => setHistoryModalOpen(true)}
          >
            <History size={16} />
            {zh ? "历史记录" : "History"}
          </button>
          <span className="tool-separator" />
          <button
            className="icon-button"
            onClick={toggleQuickTheme}
            title={isDark ? t.themeLight : t.themeDark}
          >
            {isDark ? <Sun size={17} /> : <Moon size={17} />}
          </button>
          <button
            className="icon-button"
            title={t.tabSettings}
            onClick={() => setSettingsOpen(true)}
          >
            <Settings2 size={18} />
          </button>
        </div>
      </header>
      {errorMessage && (
        <div role="alert" className="error-line">
          <CircleAlert size={17} />
          {errorMessage}
          <button
            className="push icon-button"
            onClick={() => setErrorMessage(null)}
          >
            <X size={16} />
          </button>
        </div>
      )}
      {!isTauriRuntime() && (
        <div className="browser-info">{t.browserPreviewBanner}</div>
      )}
      {activeTab === "restore" ? (
        <main className="restore-page">
          <ProgressBar
            running={running}
            progress={progress}
            warnings={liveWarnings}
          />
          <RestorePanel
            running={running}
            onStartTask={() => {
              resetRunState();
              setRunning(true);
            }}
            onFinishTask={() => setRunning(false)}
            onError={setErrorMessage}
          />
        </main>
      ) : applyResult ? (
        <RunSummary
          result={applyResult}
          back={() => setApplyResult(null)}
          start={() => {
            onSourceChange("");
            setOutputDir("");
          }}
        />
      ) : (
        <>
          {reviewing && scanResult ? (
            <EntityReview
              scan={scanResult}
              key={scanResult.source_revision}
              entities={entities}
              substitutions={buildPayload(true).rules}
              suffix={settings.defaultOutputSuffix.trim() || "_masked"}
              outputDir={outputDir}
              selected={selectedEntityKeys}
              excludedPaths={excludedPaths}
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
              onBack={() => setShowReview(false)}
              onOptions={() => setShowReview(false)}
              onScope={() => setScopeOpen(true)}
            />
          ) : (
            <main className="work-area">
              <section className="setup-panel">
                <h1>{zh ? "识别设置" : "Detection settings"}</h1>
                <AutoPrivacyBar
                  enabled={autoDetect}
                  selectedTypes={autoDetectTypes}
                  whitelistText={whitelistText}
                  disabled={running}
                  onToggleEnabled={setAutoDetect}
                  onToggleType={handleTogglePrivacyType}
                  onWhitelistChange={setWhitelistText}
                />
                <div className="scope-settings">
                  <h3>{zh ? "处理范围" : "Scope"}</h3>
                  {scopeControls.map(([key, label]) => (
                    <label key={key}>
                      <input
                        type="checkbox"
                        disabled={running}
                        checked={options[key]}
                        onChange={() =>
                          setOptions((previous) => ({
                            ...previous,
                            [key]: !previous[key],
                          }))
                        }
                      />
                      {label}
                    </label>
                  ))}
                </div>
                <button
                  className="add-manual"
                  onClick={openRules}
                  disabled={running}
                >
                  <Plus size={16} />
                  {zh ? "补充替换词" : "Manual replacements"}
                  {manualRules.length > 0 && <span>{manualRules.length}</span>}
                  <ChevronRight size={16} className="push" />
                </button>
              </section>
              <DropZone
                sourceDir={sourceDir}
                outputDir={outputDir}
                disabled={running}
                onSourceChange={onSourceChange}
                onOutputChange={setOutputDir}
                onError={setErrorMessage}
              />
            </main>
          )}
          <footer className="bottom-dock">
            {reviewing && scanResult ? (
              <>
                <strong>
                  {zh
                    ? "已选 " + selectedCount + " 项"
                    : selectedCount + " selected"}
                </strong>
                {choices > 0 && (
                  <span className="warning-label">
                    <CircleAlert size={15} />
                    {zh ? choices + " 项待确认" : choices + " to review"}
                  </span>
                )}
                <button
                  className="text-button scope-link"
                  onClick={() => setScopeOpen(true)}
                >
                  <Files size={16} />
                  {zh ? "文件与表格" : "Files and columns"}
                  {!!scanResult.table_columns?.length && (
                    <span>
                      {zh
                        ? columnCount +
                          " / " +
                          scanResult.table_columns.length +
                          " 列"
                        : columnCount + " columns"}
                    </span>
                  )}
                  {warningCount > 0 && (
                    <span className="warning-label">{warningSummary}</span>
                  )}
                </button>
                <div className="dock-buttons push">
                  <button
                    className="icon-button"
                    disabled={running}
                    onClick={handleScan}
                    title={zh ? "重新扫描" : "Rescan"}
                  >
                    <RefreshCw size={16} />
                  </button>
                  <button className="tool-button" onClick={openRules}>
                    <Plus size={16} />
                    {zh ? "补充替换词" : "Add terms"}
                  </button>
                  <button
                    className="tool-button primary"
                    onClick={handleApply}
                    disabled={running}
                  >
                    <CopyCheck size={17} />
                    {noReplacements
                      ? zh
                        ? "生成副本"
                        : "Create copy"
                      : t.btnApply}
                  </button>
                </div>
              </>
            ) : (
              <>
                <span className="offline">
                  <ShieldCheck size={17} />
                  {actionHint()}
                </span>
                <div className="dock-buttons push">
                  {scanResult && (
                    <button
                      className="tool-button"
                      onClick={() => setShowReview(true)}
                    >
                      {zh ? "返回核对" : "Return to review"}
                    </button>
                  )}
                  <button
                    className="tool-button primary"
                    onClick={handleScan}
                    disabled={scanDisabled}
                  >
                    <ScanSearch size={17} />
                    {scanResult ? (zh ? "重新扫描" : "Rescan") : t.btnDryRun}
                  </button>
                </div>
              </>
            )}
          </footer>
        </>
      )}
      {running && activeTab === "mask" && (
        <div className="veil progress-veil" role="status">
          <div className="progress-card">
            <ProgressBar
              running={running}
              progress={progress}
              warnings={liveWarnings.slice(-2)}
            />
          </div>
        </div>
      )}

      {rulesOpen && (
        <div className="veil" onClick={() => setRulesOpen(false)}>
          <div
            className="dialog-body"
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
          >
            <RuleEditor
              rules={rules}
              disabled={running}
              historyCount={historyRecords.length}
              termHistoryIndex={termHistoryIndex}
              historyRecords={historyRecords}
              onRulesChange={setRules}
              onOpenHistory={() => {
                setRulesOpen(false);
                setHistoryModalOpen(true);
              }}
              onApplyHistoryRecord={handleApplyHistoryRecord}
              onError={setErrorMessage}
            />
            <div className="dialog-actions">
              <button
                className="tool-button"
                onClick={() => setRulesOpen(false)}
              >
                {zh ? "关闭" : "Close"}
              </button>
              {sourceDir && (
                <button
                  className="tool-button primary"
                  disabled={scanDisabled}
                  onClick={() => {
                    setRulesOpen(false);
                    handleScan();
                  }}
                >
                  {t.btnDryRun}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
      {scopeOpen && scanResult && (
        <div className="veil" onClick={() => setScopeOpen(false)}>
          <div
            className="dialog-body scope-dialog"
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="dialog-title">
              <h2>{zh ? "文件与表格" : "Files and columns"}</h2>
              <button
                className="icon-button push"
                onClick={() => setScopeOpen(false)}
                title={zh ? "关闭" : "Close"}
              >
                <X size={18} />
              </button>
            </div>
            <Warnings items={scanResult.warnings} />
            <ColumnPreview
              tableColumns={scanResult.table_columns ?? []}
              columnStrategies={columnStrategies}
              excludedPaths={excludedPaths}
              disabled={running}
              onChangeColumnStrategy={(key, strategy) =>
                setColumnStrategies((prev) => ({ ...prev, [key]: strategy }))
              }
              onSyncSchemaStrategy={handleSyncSchemaStrategy}
            />
            <PreviewTable
              scanResult={scanResult}
              excludedPaths={excludedPaths}
              disabled={running}
              onToggleExclude={handleToggleExclude}
            />
            <div className="dialog-actions">
              <button
                className="tool-button primary"
                onClick={() => setScopeOpen(false)}
              >
                {zh ? "完成核对" : "Done"}
              </button>
            </div>
          </div>
        </div>
      )}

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
