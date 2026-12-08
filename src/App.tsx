import { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Play,
  RotateCcw,
  ScanSearch,
  Shield,
} from "lucide-react";
import { DropZone } from "./components/DropZone";
import { PreviewTable } from "./components/PreviewTable";
import { ProgressBar } from "./components/ProgressBar";
import { RestorePanel } from "./components/RestorePanel";
import { RuleEditor } from "./components/RuleEditor";
import {
  isTauriRuntime,
  openInFileManager,
  runEngineApply,
  runEngineScan,
  subscribeEngineEvents,
} from "./lib/sidecar";
import type {
  ApplyResult,
  EngineWarning,
  ProgressEvent,
  ReplacementRule,
  ScanResult,
  TaskConfigPayload,
  TaskOptions,
} from "./types/engine";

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

export default function App() {
  const [activeTab, setActiveTab] = useState<"mask" | "restore">("mask");
  const [sourceDir, setSourceDir] = useState("");
  const [outputDir, setOutputDir] = useState("");
  const [rules, setRules] = useState<ReplacementRule[]>(INITIAL_RULES);
  const [options, setOptions] = useState<TaskOptions>(INITIAL_OPTIONS);

  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<ProgressEvent | null>(null);
  const [liveWarnings, setLiveWarnings] = useState<EngineWarning[]>([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [scanResult, setScanResult] = useState<ScanResult | null>(null);
  const [excludedPaths, setExcludedPaths] = useState<Set<string>>(new Set());
  const [applyResult, setApplyResult] = useState<ApplyResult | null>(null);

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

  const buildPayload = (): TaskConfigPayload => ({
    source_dir: sourceDir.trim(),
    output_dir: outputDir.trim() || undefined,
    rules: rules
      .filter((r) => r.find.trim().length > 0)
      .map((r) => ({
        find: r.find,
        replace: r.replace,
        case_sensitive: r.case_sensitive,
      })),
    options,
    exclude_paths: Array.from(excludedPaths),
  });

  const resetRunState = () => {
    setErrorMessage(null);
    setProgress(null);
    setLiveWarnings([]);
  };

  const handleScan = async () => {
    if (!sourceDir.trim()) {
      setErrorMessage("请先选择或拖拽需要脱敏的源文件夹");
      return;
    }
    resetRunState();
    setApplyResult(null);
    setExcludedPaths(new Set());
    setRunning(true);
    try {
      const res = await runEngineScan({
        ...buildPayload(),
        exclude_paths: [],
      });
      setScanResult(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
    }
  };

  const handleApply = async () => {
    if (!sourceDir.trim()) {
      setErrorMessage("请先选择或拖拽需要脱敏的源文件夹");
      return;
    }
    resetRunState();
    setApplyResult(null);
    setRunning(true);
    try {
      const res = await runEngineApply(buildPayload());
      setApplyResult(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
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

  return (
    <div className="min-h-screen bg-slate-50 pb-12">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-slate-900">
                Folder Cloak
              </h1>
              <p className="text-[11px] text-slate-500">
                离线文档与文件夹批量脱敏工具 · 100% 本地运行
              </p>
            </div>
          </div>

          <nav className="flex rounded-xl bg-slate-100 p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => setActiveTab("mask")}
              className={`rounded-lg px-3.5 py-1.5 transition ${
                activeTab === "mask"
                  ? "bg-white text-indigo-700 shadow-2xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              脱敏处理
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("restore")}
              className={`inline-flex items-center gap-1 rounded-lg px-3.5 py-1.5 transition ${
                activeTab === "restore"
                  ? "bg-white text-indigo-700 shadow-2xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              映射还原
            </button>
          </nav>
        </div>
      </header>

      <main className="mx-auto mt-6 max-w-5xl space-y-5 px-6">
        {!isTauriRuntime() && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
            当前正在浏览器中预览界面；运行 <code className="rounded bg-amber-100 px-1 py-0.5">npm run tauri dev</code> 后即可使用原生文件夹拖拽、系统文件选择器与本地 Python Sidecar 引擎。
          </div>
        )}

        {errorMessage && (
          <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <span className="break-all">{errorMessage}</span>
          </div>
        )}

        <ProgressBar
          running={running}
          progress={progress}
          warnings={liveWarnings}
        />

        {activeTab === "mask" ? (
          <>
            <DropZone
              sourceDir={sourceDir}
              outputDir={outputDir}
              disabled={running}
              onSourceChange={(p) => {
                setSourceDir(p);
                setScanResult(null);
                setApplyResult(null);
              }}
              onOutputChange={setOutputDir}
              onError={setErrorMessage}
            />

            <RuleEditor
              rules={rules}
              options={options}
              disabled={running}
              onRulesChange={setRules}
              onOptionsChange={setOptions}
              onError={setErrorMessage}
            />

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-xs">
              <p className="text-xs text-slate-500">
                建议先执行「Dry-Run 扫描预览」核对命中项与公式/扫描件告警，再正式执行脱敏。
              </p>
              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  disabled={running || !sourceDir.trim()}
                  onClick={handleScan}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <ScanSearch className="h-4 w-4" />
                  Dry-Run 扫描预览
                </button>
                <button
                  type="button"
                  disabled={running || !sourceDir.trim()}
                  onClick={handleApply}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5 fill-current" />
                  开始复制并脱敏
                </button>
              </div>
            </div>

            {scanResult && (
              <PreviewTable
                scanResult={scanResult}
                excludedPaths={excludedPaths}
                disabled={running}
                onToggleExclude={handleToggleExclude}
              />
            )}

            {applyResult && (
              <section className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5 text-xs text-emerald-900">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-start gap-2.5">
                    <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                    <div>
                      <p className="text-sm font-semibold text-emerald-950">
                        脱敏完成，已安全输出至新目录
                      </p>
                      <p className="mt-1 text-emerald-800">
                        处理文档 {applyResult.stats.files_processed} 份 · 修改{" "}
                        {applyResult.stats.files_modified} 份 · 清理元数据{" "}
                        {applyResult.stats.metadata_cleared} 份 · 重命名路径{" "}
                        {applyResult.stats.items_renamed} 项
                      </p>
                      <p className="mt-1 font-mono text-[11px] text-emerald-700">
                        映射表：{applyResult.map_path}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => openInFileManager(applyResult.output_dir)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-white px-3.5 py-2 font-semibold text-emerald-700 shadow-2xs hover:bg-emerald-100"
                  >
                    打开输出目录
                    <ExternalLink className="h-3.5 w-3.5" />
                  </button>
                </div>
              </section>
            )}
          </>
        ) : (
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
    </div>
  );
}
