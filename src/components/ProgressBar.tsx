import { AlertTriangle, Loader2 } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import type { EngineWarning, ProgressEvent } from "../types/engine";

interface ProgressBarProps {
  running: boolean;
  progress: ProgressEvent | null;
  warnings: EngineWarning[];
}

export function ProgressBar({ running, progress, warnings }: ProgressBarProps) {
  const { t } = useSettings();

  if (!running && !progress && warnings.length === 0) return null;

  const stageLabels: Record<string, string> = {
    scan: t.stageScan,
    copy: t.stageCopy,
    content: t.stageContent,
    rename: t.stageRename,
    restore_names: t.stageRestoreNames,
    restore_content: t.stageRestoreContent,
  };

  const percent = progress ? Math.min(100, Math.max(0, progress.percent)) : 0;
  const stageText = progress
    ? stageLabels[progress.stage] ?? progress.stage
    : t.stageInit;

  return (
    <section className="rounded-2xl border border-indigo-100 bg-indigo-50/40 p-4 dark:border-indigo-900/60 dark:bg-indigo-950/30">
      <div className="mb-2 flex items-center justify-between text-xs">
        <div className="flex items-center gap-2 font-medium text-indigo-900 dark:text-indigo-200">
          {running && (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600 dark:text-indigo-400" />
          )}
          <span>{stageText}</span>
          {progress?.message && (
            <span className="font-normal text-slate-500 dark:text-slate-400">
              · {progress.message}
            </span>
          )}
        </div>
        <span className="font-mono font-semibold text-indigo-700 dark:text-indigo-300">
          {percent.toFixed(1)}%
        </span>
      </div>

      <div className="h-2 w-full overflow-hidden rounded-full bg-indigo-100 dark:bg-indigo-950">
        <div
          className="h-full rounded-full bg-indigo-600 transition-all duration-150 dark:bg-indigo-500"
          style={{ width: `${percent}%` }}
        />
      </div>

      {progress?.path && (
        <p className="mt-1.5 truncate font-mono text-[11px] text-slate-500 dark:text-slate-400">
          {t.currentProcessing}
          {progress.path}
        </p>
      )}

      {warnings.length > 0 && (
        <div className="mt-3 max-h-28 space-y-1 overflow-y-auto">
          {warnings.map((w, idx) => (
            <div
              key={idx}
              className="flex items-start gap-1.5 rounded-lg bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>
                {w.path ? `[${w.path}] ` : ""}
                {w.message}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
