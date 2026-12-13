import { useEffect, useMemo, useState } from "react";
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
  Sparkles,
  Sun,
  X,
} from "lucide-react";
import { AutoPrivacyBar } from "./components/AutoPrivacyBar";
import { DropZone } from "./components/DropZone";
import { ExtractedEntitiesModal } from "./components/ExtractedEntitiesModal";
import { HistoryModal } from "./components/HistoryModal";
import { PreviewTable } from "./components/PreviewTable";
import { ProgressBar } from "./components/ProgressBar";
import { RestorePanel } from "./components/RestorePanel";
import { RuleEditor } from "./components/RuleEditor";
import { SettingsPanel } from "./components/SettingsPanel";
import {
  SmartPreviewPanel,
  makeColumnKey,
  makeEntityKey,
} from "./components/SmartPreviewPanel";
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

const INITIAL_RULES: ReplacementRule[] = [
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

const ALL_PRIVACY_TYPES: PrivacyEntityType[] = [
  "id_number",
  "phone",
  "bank_card",
  "email",
  "person",
  "org",
  "address",
  "other",
];

function loadSavedRules(remember: boolean): ReplacementRule[] {
  if (!remember) return INITIAL_RULES;
  try {
    const raw = localStorage.getItem(RULES_STORAGE_KEY);
    if (!raw) return INITIAL_RULES;
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed) && parsed.length > 0) return parsed;
  } catch {
    // Fallback to default rules
  }
  return INITIAL_RULES;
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

  // Auto-detect privacy (6-country Layer 1+2 + Large Excel Column Profiling)
  const [autoDetect, setAutoDetect] = useState(true);
  const [autoDetectTypes, setAutoDetectTypes] =
    useState<PrivacyEntityType[]>(ALL_PRIVACY_TYPES);
  const [whitelistText, setWhitelistText] = useState<string>(loadSavedWhitelist);

  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<ProgressEvent | null>(null);
  const [liveWarnings, setLiveWarnings] = useState<EngineWarning[]>([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [scanResult, setScanResult] = useState<ScanResult | null>(null);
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
  const [entityModalOpen, setEntityModalOpen] = useState(false);
  const [historyModalOpen, setHistoryModalOpen] = useState(false);
  const [historyRecords, setHistoryRecords] = useState<ReplacementHistoryRecord[]>(
    () => loadHistory(),
  );
  const [applyResult, setApplyResult] = useState<ApplyResult | null>(null);

  const termHistoryIndex = useMemo(
    () => buildTermHistoryIndex(historyRecords),
    [historyRecords],
  );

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
        setEntityModalOpen(false);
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

    const manualRules = rules
      .filter((r) => r.find.trim().length > 0)
      .map((r) => ({
        find: r.find,
        replace: r.replace,
        case_sensitive: r.case_sensitive,
      }));

    const currentWhitelist = parseWhitelist();
    const wlLower = new Set(currentWhitelist.map((w) => w.toLowerCase()));
    const enabledTypeSet = new Set(autoDetectTypes);
    const hasValidScanForSmart = Boolean(includeSmartSelections && autoDetect && scanResult);

    // Merge checked auto-detected document entities ONLY when autoDetect is currently ON
    // and respecting current enabled types & whitelist (F16).
    const autoEntityRules: Array<{
      find: string;
      replace: string;
      case_sensitive?: boolean;
    }> = [];
    if (hasValidScanForSmart && scanResult?.detected_entities) {
      const existingFinds = new Set(manualRules.map((r) => r.find));
      for (const ent of scanResult.detected_entities) {
        const eKey = makeEntityKey(ent);
        if (
          selectedEntityKeys.has(eKey) &&
          enabledTypeSet.has(ent.entity_type) &&
          !wlLower.has(ent.value.trim().toLowerCase()) &&
          !existingFinds.has(ent.value)
        ) {
          const customMask =
            customEntityMasks[eKey] !== undefined
              ? customEntityMasks[eKey]
              : ent.suggested_mask;
          autoEntityRules.push({
            find: ent.value,
            replace: customMask,
            case_sensitive: false,
          });
          existingFinds.add(ent.value);
        }
      }
    }

    const tableStrategiesPayload: TableColumnStrategyInput[] = [];
    if (hasValidScanForSmart && scanResult?.table_columns) {
      for (const col of scanResult.table_columns) {
        if (!enabledTypeSet.has(col.entity_type)) continue;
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

    // F04: If user skipped Dry-Run Preview (scanResult is null) while autoDetect is ON,
    // keep options.auto_detect=true so the backend runs auto-detection automatically.
    // If user already reviewed scanResult, pass auto_detect=false so unchecked items stay excluded.
    const backendAutoDetect = includeSmartSelections
      ? autoDetect && !scanResult
      : autoDetect;

    return {
      source_dir: cleanSource,
      output_dir: resolvedOutput,
      rules: [...manualRules, ...autoEntityRules],
      options: {
        ...options,
        anonymous_file_prefix: settings.anonymousFilePrefix || "File_",
        anonymous_dir_prefix: settings.anonymousDirPrefix || "Dir_",
        scanned_pdf_min_chars: settings.scannedPdfMinChars,
        pdf_redact_fallback: settings.pdfRedactFallback || "***",
        auto_detect: backendAutoDetect,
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

  const handleScan = async (openModalAfter = false) => {
    if (!sourceDir.trim()) {
      setErrorMessage(t.errPickSourceFirst);
      return;
    }
    resetRunState();
    setApplyResult(null);
    setExcludedPaths(new Set());
    setRunning(true);
    try {
      const res = await runEngineScan({
        ...buildPayload(false),
        exclude_paths: [],
      });
      setScanResult(res);
      setCustomEntityMasks({});

      // Initialize default column strategies & select all detected entities
      const initCols: Record<string, TableColumnStrategy> = {};
      for (const col of res.table_columns ?? []) {
        initCols[makeColumnKey(col)] = col.default_strategy;
      }
      setColumnStrategies(initCols);

      const initEnts = new Set<string>();
      for (const ent of res.detected_entities ?? []) {
        // 'other' (sites/points/projects) is opt-in only: unchecked by default
        if (ent.entity_type !== "other") {
          initEnts.add(makeEntityKey(ent));
        }
      }
      setSelectedEntityKeys(initEnts);
      if (openModalAfter) {
        setEntityModalOpen(true);
      }
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
    }
  };

  const handleOpenExtractedTerms = async () => {
    if (scanResult) {
      setEntityModalOpen(true);
      return;
    }
    await handleScan(true);
  };

  const handleApply = async () => {
    if (!sourceDir.trim()) {
      setErrorMessage(t.errPickSourceFirst);
      return;
    }
    resetRunState();
    setApplyResult(null);
    setRunning(true);
    try {
      const payload = buildPayload(true);
      const res = await runEngineApply(payload);
      setApplyResult(res);

      // Auto-record applied replacement pairs into local history
      const entityTypeByVal = new Map<string, PrivacyEntityType>();
      for (const ent of scanResult?.detected_entities ?? []) {
        entityTypeByVal.set(ent.value.trim().toLowerCase(), ent.entity_type);
      }
      const appliedPairs: HistoryMappingPair[] = payload.rules
        .filter((r) => r.find.trim().length > 0)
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
      setErrorMessage(err instanceof Error ? err.message : String(err));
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
    const matchedInScan = new Set<string>();
    if (scanResult?.detected_entities?.length) {
      setCustomEntityMasks((prev) => {
        const next = { ...prev };
        for (const ent of scanResult.detected_entities ?? []) {
          const keyLower = ent.value.trim().toLowerCase();
          const hit = pairMap.get(keyLower);
          if (hit) {
            next[makeEntityKey(ent)] = hit.replace;
            matchedInScan.add(keyLower);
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

  const handlePickEntityHistory = (eKey: string, mask: string) => {
    setCustomEntityMasks((prev) => ({ ...prev, [eKey]: mask }));
    setSelectedEntityKeys((prev) => {
      const next = new Set(prev);
      next.add(eKey);
      return next;
    });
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

  const handleToggleEntity = (key: string) => {
    setSelectedEntityKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const handleToggleEntityGroup = (
    etype: PrivacyEntityType,
    selectAll: boolean,
  ) => {
    if (!scanResult?.detected_entities) return;
    setSelectedEntityKeys((prev) => {
      const next = new Set(prev);
      for (const ent of scanResult.detected_entities ?? []) {
        if (ent.entity_type === etype) {
          const k = makeEntityKey(ent);
          if (selectAll) next.add(k);
          else next.delete(k);
        }
      }
      return next;
    });
  };

  const toggleQuickTheme = () => {
    updateSettings({ theme: isDark ? "light" : "dark" });
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-12 text-slate-900 transition-colors dark:bg-slate-950 dark:text-slate-100">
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
              onClick={() => setHistoryModalOpen(true)}
              title={locale === "zh-CN" ? "历史替换记录" : "Replacement History"}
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

      <main className="mx-auto mt-6 max-w-5xl space-y-5 px-6">
        {!isTauriRuntime() && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300">
            {t.browserPreviewBanner}
          </div>
        )}

        {errorMessage && (
          <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
            <span className="break-all">{errorMessage}</span>
          </div>
        )}

        <ProgressBar
          running={running}
          progress={progress}
          warnings={liveWarnings}
        />

        {activeTab === "mask" && (
          <>
            <DropZone
              sourceDir={sourceDir}
              outputDir={outputDir}
              disabled={running}
              onSourceChange={(p) => {
                setSourceDir(p);
                setScanResult(null);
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
              onToggleEnabled={(next) => {
                setAutoDetect(next);
                setScanResult(null);
              }}
              onToggleType={(typeKey) => {
                handleTogglePrivacyType(typeKey);
                setScanResult(null);
              }}
              onWhitelistChange={(val) => {
                setWhitelistText(val);
                setScanResult(null);
              }}
            />

            <RuleEditor
              rules={rules}
              options={options}
              disabled={running}
              historyCount={historyRecords.length}
              termHistoryIndex={termHistoryIndex}
              historyRecords={historyRecords}
              onRulesChange={setRules}
              onOptionsChange={(nextOpts) => {
                setOptions(nextOpts);
                if (nextOpts.replace_content !== options.replace_content) {
                  setScanResult(null);
                }
              }}
              onOpenHistory={() => setHistoryModalOpen(true)}
              onApplyHistoryRecord={handleApplyHistoryRecord}
              onError={setErrorMessage}
            />

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {t.actionBarHint}
              </p>
              <div className="flex flex-wrap items-center gap-2.5">
                {autoDetect && (
                  <button
                    type="button"
                    disabled={running || !sourceDir.trim()}
                    onClick={handleOpenExtractedTerms}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-violet-200 bg-violet-50 px-3.5 py-2 text-xs font-semibold text-violet-700 hover:bg-violet-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-violet-900 dark:bg-violet-950/60 dark:text-violet-300 dark:hover:bg-violet-950"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    {locale === "zh-CN"
                      ? `自动提取词${scanResult ? ` (${scanResult.detected_entities?.length ?? 0})` : ""}`
                      : `Extracted Terms${scanResult ? ` (${scanResult.detected_entities?.length ?? 0})` : ""}`}
                  </button>
                )}
                <button
                  type="button"
                  disabled={running || !sourceDir.trim()}
                  onClick={() => handleScan(false)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-indigo-900 dark:bg-indigo-950/60 dark:text-indigo-300 dark:hover:bg-indigo-950"
                >
                  <ScanSearch className="h-4 w-4" />
                  {t.btnDryRun}
                </button>
                <button
                  type="button"
                  disabled={running || !sourceDir.trim()}
                  onClick={handleApply}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5 fill-current" />
                  {t.btnApply}
                </button>
              </div>
            </div>

            {scanResult && (
              <>
                <SmartPreviewPanel
                  tableColumns={scanResult.table_columns ?? []}
                  columnStrategies={columnStrategies}
                  detectedEntities={scanResult.detected_entities ?? []}
                  selectedEntityKeys={selectedEntityKeys}
                  customEntityMasks={customEntityMasks}
                  historyRecords={historyRecords}
                  disabled={running}
                  onChangeColumnStrategy={(colKey, st) =>
                    setColumnStrategies((prev) => ({ ...prev, [colKey]: st }))
                  }
                  onSyncSchemaStrategy={handleSyncSchemaStrategy}
                  onToggleEntity={handleToggleEntity}
                  onToggleEntityGroup={handleToggleEntityGroup}
                  onOpenEntityModal={() => setEntityModalOpen(true)}
                  onApplyHistoryRecord={handleApplyHistoryRecord}
                />

                <PreviewTable
                  scanResult={scanResult}
                  excludedPaths={excludedPaths}
                  disabled={running}
                  onToggleExclude={handleToggleExclude}
                />
              </>
            )}

            {applyResult && (() => {
              const preShareWarnings = (applyResult.warnings ?? []).filter(
                (w) => w.code !== "legacy_office_converted",
              );
              const hasReviewIssues = preShareWarnings.length > 0;
              return (
                <section className={`space-y-3 rounded-2xl border p-5 text-xs ${
                  hasReviewIssues
                    ? "border-amber-200 bg-amber-50/60 text-amber-950 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
                    : "border-emerald-200 bg-emerald-50/70 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200"
                }`}>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-start gap-2.5">
                      {hasReviewIssues ? (
                        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600 dark:text-amber-400" />
                      ) : (
                        <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                      )}
                      <div>
                        <p className={`text-sm font-semibold ${
                          hasReviewIssues
                            ? "text-amber-950 dark:text-amber-100"
                            : "text-emerald-950 dark:text-emerald-100"
                        }`}>
                          {t.applyDoneTitle}
                        </p>
                        <p className={`mt-1 ${
                          hasReviewIssues
                            ? "text-amber-800 dark:text-amber-300"
                            : "text-emerald-800 dark:text-emerald-300"
                        }`}>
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
                        <p className={`mt-1.5 font-mono text-[11px] ${
                          hasReviewIssues
                            ? "font-semibold text-amber-800 dark:text-amber-300"
                            : "text-emerald-700 dark:text-emerald-400"
                        }`}>
                          {hasReviewIssues
                            ? t.outputNeedsReviewLabel
                            : t.outputShareReadyLabel}
                          {applyResult.output_dir}
                        </p>
                        <p className={`mt-0.5 font-mono text-[11px] ${
                          hasReviewIssues
                            ? "text-amber-700 dark:text-amber-400"
                            : "text-emerald-700 dark:text-emerald-400"
                        }`}>
                          {t.mapFileLabel}
                          {applyResult.map_path}
                          {t.mapOutsideNote}
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => openInFileManager(applyResult.output_dir)}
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
                            {w.path ? <span className="font-mono font-medium">{w.path}: </span> : null}
                            {w.message}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </section>
              );
            })()}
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

      {/* Categorized Auto-Extracted Terms & Custom Replacement Modal */}
      <ExtractedEntitiesModal
        open={entityModalOpen}
        detectedEntities={scanResult?.detected_entities ?? []}
        selectedEntityKeys={selectedEntityKeys}
        customEntityMasks={customEntityMasks}
        historyRecords={historyRecords}
        termHistoryIndex={termHistoryIndex}
        disabled={running}
        onClose={() => setEntityModalOpen(false)}
        onToggleEntity={handleToggleEntity}
        onToggleEntityGroup={handleToggleEntityGroup}
        onChangeEntityMask={(key, mask) =>
          setCustomEntityMasks((prev) => ({ ...prev, [key]: mask }))
        }
        onResetEntityMask={(key) =>
          setCustomEntityMasks((prev) => {
            const next = { ...prev };
            delete next[key];
            return next;
          })
        }
        onPickEntityHistory={handlePickEntityHistory}
        onApplyHistoryRecord={handleApplyHistoryRecord}
      />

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
