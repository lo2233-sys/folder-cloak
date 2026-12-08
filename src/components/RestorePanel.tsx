import { useState } from "react";
import { CheckCircle2, ExternalLink, FileJson, RotateCcw } from "lucide-react";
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
          const parent = picked.replace(/[\\/][^\\/]+$/, "");
          setTargetDir(`${parent}_restored`);
        }
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    }
  };

  const handlePickTarget = async () => {
    try {
      const picked = await pickFolder("选择还原目标目录");
      if (picked) setTargetDir(picked);
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleRestore = async () => {
    if (!mapPath.trim() || !targetDir.trim()) {
      onError("请先选择 cloak_map.json 映射表和还原目标目录");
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
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    } finally {
      onFinishTask();
    }
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
      <div className="mb-4">
        <h2 className="flex items-center gap-2 text-base font-semibold text-slate-800">
          <RotateCcw className="h-4 w-4 text-indigo-600" />
          导入映射表一键还原
        </h2>
        <p className="mt-1 text-xs text-slate-500">
          选择脱敏时生成的 <code className="rounded bg-slate-100 px-1 py-0.5">cloak_map.json</code>，按操作逆序完整还原目录结构与文件名；支持同步还原可逆的 Word/Excel/PPT 文本。
        </p>
      </div>

      <div className="space-y-4">
        <div>
          <label className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-700">
            <FileJson className="h-3.5 w-3.5 text-indigo-500" />
            cloak_map.json 路径
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              disabled={running}
              value={mapPath}
              onChange={(e) => setMapPath(e.target.value)}
              placeholder="/path/to/masked_dir/cloak_map.json"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
            />
            <button
              type="button"
              disabled={running}
              onClick={handlePickMap}
              className="shrink-0 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              选择映射表
            </button>
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">
            还原输出目录（新建目录则自动复制后还原；指向已有脱敏目录则原地还原）
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              disabled={running}
              value={targetDir}
              onChange={(e) => setTargetDir(e.target.value)}
              placeholder="/path/to/restored_dir"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
            />
            <button
              type="button"
              disabled={running}
              onClick={handlePickTarget}
              className="shrink-0 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              选择目录
            </button>
          </div>
        </div>

        <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            disabled={running}
            checked={restoreContent}
            onChange={(e) => setRestoreContent(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
          />
          <span>同时反向还原 Word / Excel / PPT 文档内部文本（PDF 已物理擦除不可逆）</span>
        </label>

        <div className="pt-2">
          <button
            type="button"
            disabled={running || !mapPath.trim() || !targetDir.trim()}
            onClick={handleRestore}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white shadow-xs hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RotateCcw className="h-4 w-4" />
            开始一键还原
          </button>
        </div>
      </div>

      {result && (
        <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-900">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              还原完成：已恢复 {result.stats.paths_restored} 个路径，还原{" "}
              {result.stats.content_restored_files} 份 Office 文档内容
            </div>
            <button
              type="button"
              onClick={() => openInFileManager(result.target_dir)}
              className="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1 font-medium text-emerald-700 shadow-2xs hover:bg-emerald-100"
            >
              打开目录
              <ExternalLink className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
