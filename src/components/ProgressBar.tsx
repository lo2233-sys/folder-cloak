import { AlertTriangle, Loader2 } from "lucide-react";
import type { EngineWarning, ProgressEvent } from "../types/engine";

interface ProgressBarProps {
  running: boolean;
  progress: ProgressEvent | null;
  warnings: EngineWarning[];
}

const STAGE_LABELS: Record<string, string> = {
  scan: "Dry-Run 扫描",
  copy: "安全复制原目录",
  content: "处理文档内容与元数据",
  rename: "自底向上重命名",
  restore_names: "还原文件与目录名",
  restore_content: "还原 Office 文档内容",
};

export function ProgressBar({ running, progress, warnings }: ProgressBarProps) {
  if (!running && !progress && warnings.length === 0) return null;

  const percent = progress ? Math.min(100, Math.max(0, progress.percent)) : 0;
  const stageText = progress
    ? STAGE_LABELS[progress.stage] ?? progress.stage
    : "正在初始化引擎";

  return (
    <section className="rounded-2xl border border-indigo-100 bg-indigo-50/40 p-4">
      <div className="mb-2 flex items-center justify-between text-xs">
        <div className="flex items-center gap-2 font-medium text-indigo-900">
          {running && <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />}
          <span>{stageText}</span>
          {progress?.message && (
            <span className="font-normal text-slate-500">
              · {progress.message}
            </span>
          )}
        </div>
        <span className="font-mono font-semibold text-indigo-700">
          {percent.toFixed(1)}%
        </span>
      </div>

      <div className="h-2 w-full overflow-hidden rounded-full bg-indigo-100">
        <div
          className="h-full rounded-full bg-indigo-600 transition-all duration-150"
          style={{ width: `${percent}%` }}
        />
      </div>

      {progress?.path && (
        <p className="mt-1.5 truncate font-mono text-[11px] text-slate-500">
          当前处理：{progress.path}
        </p>
      )}

      {warnings.length > 0 && (
        <div className="mt-3 max-h-28 space-y-1 overflow-y-auto">
          {warnings.map((w, idx) => (
            <div
              key={idx}
              className="flex items-start gap-1.5 rounded-lg bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-800"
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
