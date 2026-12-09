import { useState } from "react";
import { CheckCircle2, ExternalLink, FileJson, RotateCcw } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import { formatMsg } from "../i18n/translations";
import {
  openInFileManager,
  pickFolder,
  pickMapFile,
  runEngineRestore,
} from "../lib/sidecar";
import type { RestoreResult } from "../types/engine";

interface RestorePanelProps {
  running: boolean;
  onStartTask: () => void;
  onFinishTask: () => void;
  onError: (msg: string) => void;
}

export function RestorePanel({
  running,
  onStartTask,
  onFinishTask,
  onError,
}: RestorePanelProps) {
  const { settings, t } = useSettings();
  const [mapPath, setMapPath] = useState("");
  const [targetDir, setTargetDir] = useState("");
  const [restoreContent, setRestoreContent] = useState(true);
  const [result, setResult] = useState<RestoreResult | null>(null);

  const handlePickMap = async () => {
    try {
      const picked = await pickMapFile();
      if (picked) {
        setMapPath(picked);
        if (!targetDir) {
          if (picked.endsWith("_cloak_map.json")) {
            const base = picked.slice(0, -"_cloak_map.json".length);
            setTargetDir(`${base}_restored`);
          } else {
            const parent = picked.replace(/[\\/][^\\/]+$/, "");
            setTargetDir(`${parent}_restored`);
          }
        }
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    }
  };

  const handlePickTarget = async () => {
    try {
      const picked = await pickFolder(t.restoreTargetLabel);
      if (picked) setTargetDir(picked);
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleRestore = async () => {
    if (!mapPath.trim() || !targetDir.trim()) {
      onError(t.errPickMapAndTarget);
      return;
    }
    setResult(null);
    onStartTask();
    try {
      const res = await runEngineRestore(
        mapPath.trim(),
        targetDir.trim(),
        restoreContent,
      );
      setResult(res);
      if (settings.autoOpenOutput) {
        openInFileManager(res.target_dir).catch(() => {});
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    } finally {
      onFinishTask();
    }
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-4">
        <h2 className="flex items-center gap-2 text-base font-semibold text-slate-800 dark:text-slate-100">
          <RotateCcw className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {t.restoreTitle}
        </h2>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          {t.restoreDesc}
        </p>
      </div>

      <div className="space-y-4">
        <div>
          <label className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-300">
            <FileJson className="h-3.5 w-3.5 text-indigo-500 dark:text-indigo-400" />
            {t.mapPathLabel}
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              disabled={running}
              value={mapPath}
              onChange={(e) => setMapPath(e.target.value)}
              placeholder="/path/to/masked_dir_cloak_map.json"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:focus:ring-indigo-950"
            />
            <button
              type="button"
              disabled={running}
              onClick={handlePickMap}
              className="shrink-0 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {t.pickMapBtn}
            </button>
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
            {t.restoreTargetLabel}
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              disabled={running}
              value={targetDir}
              onChange={(e) => setTargetDir(e.target.value)}
              placeholder="/path/to/restored_dir"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:focus:ring-indigo-950"
            />
            <button
              type="button"
              disabled={running}
              onClick={handlePickTarget}
              className="shrink-0 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {t.pickDirBtn}
            </button>
          </div>
        </div>

        <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-700 dark:text-slate-300">
          <input
            type="checkbox"
            disabled={running}
            checked={restoreContent}
            onChange={(e) => setRestoreContent(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600 dark:border-slate-600"
          />
          <span>{t.restoreContentCheck}</span>
        </label>

        <div className="pt-2">
          <button
            type="button"
            disabled={running || !mapPath.trim() || !targetDir.trim()}
            onClick={handleRestore}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white shadow-xs hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RotateCcw className="h-4 w-4" />
            {t.btnStartRestore}
          </button>
        </div>
      </div>

      {result && (
        <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold">
              <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              {formatMsg(t.restoreDoneSummary, {
                paths: result.stats.paths_restored,
                files: result.stats.content_restored_files,
              })}
            </div>
            <button
              type="button"
              onClick={() => openInFileManager(result.target_dir)}
              className="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1 font-medium text-emerald-700 shadow-2xs hover:bg-emerald-100 dark:bg-emerald-900 dark:text-emerald-100 dark:hover:bg-emerald-800"
            >
              {t.openDirBtn}
              <ExternalLink className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
