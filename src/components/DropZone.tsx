import { useEffect, useState } from "react";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { FolderOpen, FolderOutput, ShieldCheck, Upload } from "lucide-react";
import { isTauriRuntime, pickFolder } from "../lib/sidecar";

interface DropZoneProps {
  sourceDir: string;
  outputDir: string;
  disabled?: boolean;
  onSourceChange: (path: string) => void;
  onOutputChange: (path: string) => void;
  onError: (msg: string) => void;
}

export function DropZone({
  sourceDir,
  outputDir,
  disabled,
  onSourceChange,
  onOutputChange,
  onError,
}: DropZoneProps) {
  const [isDragging, setIsDragging] = useState(false);

  useEffect(() => {
    if (!isTauriRuntime()) return;
    let unlisten: (() => void) | undefined;

    getCurrentWebview()
      .onDragDropEvent((event) => {
        if (disabled) return;
        if (event.payload.type === "over") {
          setIsDragging(true);
        } else if (event.payload.type === "leave") {
          setIsDragging(false);
        } else if (event.payload.type === "drop") {
          setIsDragging(false);
          const first = event.payload.paths?.[0];
          if (first) {
            onSourceChange(first);
          }
        }
      })
      .then((fn) => {
        unlisten = fn;
      })
      .catch(() => {
        // Ignore if drag-drop listener is unavailable in preview
      });

    return () => {
      if (unlisten) unlisten();
    };
  }, [disabled, onSourceChange]);

  const handlePickSource = async () => {
    try {
      const picked = await pickFolder("选择需要脱敏的源文件夹");
      if (picked) onSourceChange(picked);
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    }
  };

  const handlePickOutput = async () => {
    try {
      const picked = await pickFolder("选择安全输出目录（留空则自动新建 _masked 目录）");
      if (picked) onOutputChange(picked);
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <FolderOpen className="h-4 w-4 text-indigo-600" />
          1. 选择目标文件夹
        </h2>
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
          <ShieldCheck className="h-3.5 w-3.5" />
          只读复制，绝不覆盖原目录
        </span>
      </div>

      <div
        onClick={() => !disabled && handlePickSource()}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-6 text-center transition ${
          isDragging
            ? "border-indigo-500 bg-indigo-50/70"
            : "border-slate-300 bg-slate-50/70 hover:border-indigo-400 hover:bg-indigo-50/30"
        } ${disabled ? "pointer-events-none opacity-60" : ""}`}
      >
        <Upload className="mb-2 h-6 w-6 text-indigo-500" />
        <p className="text-sm font-medium text-slate-700">
          拖拽文件夹到此处，或点击选择目录
        </p>
        <p className="mt-1 text-xs text-slate-500">
          支持 .docx / .xlsx / .xlsm / .pptx / .pdf / .md / .txt 等文本；.doc / .xls / .ppt 自动转新版后处理
        </p>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-600">
            源目录路径
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              value={sourceDir}
              disabled={disabled}
              onChange={(e) => onSourceChange(e.target.value)}
              placeholder="/path/to/source_folder"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
            />
            <button
              type="button"
              disabled={disabled}
              onClick={handlePickSource}
              className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              浏览
            </button>
          </div>
        </div>

        <div>
          <label className="mb-1 flex items-center gap-1 text-xs font-medium text-slate-600">
            <FolderOutput className="h-3.5 w-3.5 text-slate-400" />
            输出目录（可选，默认同级新建 _masked）
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              value={outputDir}
              disabled={disabled}
              onChange={(e) => onOutputChange(e.target.value)}
              placeholder={sourceDir ? `${sourceDir}_masked` : "自动生成"}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
            />
            <button
              type="button"
              disabled={disabled}
              onClick={handlePickOutput}
              className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              选择
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
