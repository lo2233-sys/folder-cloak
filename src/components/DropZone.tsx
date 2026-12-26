import { useEffect, useState } from "react";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { FolderOpen, FolderOutput, ShieldCheck, Upload } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import { isTauriRuntime, pickFolder, pickSourceFile } from "../lib/sidecar";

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
  const { t, locale } = useSettings();
  const [isDragging, setIsDragging] = useState(false);

  useEffect(() => {
    if (!isTauriRuntime()) return;
    let unlisten: (() => void) | undefined;
    let disposed = false;

    getCurrentWebview()
      .onDragDropEvent((event) => {
        if (disabled || disposed) return;
        if (event.payload.type === "over") {
          setIsDragging(true);
        } else if (event.payload.type === "leave") {
          setIsDragging(false);
        } else if (event.payload.type === "drop") {
          setIsDragging(false);
          if (event.payload.paths.length > 1) {
            onError(
              locale === "zh-CN"
                ? "一次请拖入一个文件或一个文件夹。批量处理请拖入文件夹。"
                : "Drop one file or one folder. For a batch, drop its folder.",
            );
            return;
          }
          const first = event.payload.paths?.[0];
          if (first) {
            onSourceChange(first);
          }
        }
      })
      .then((fn) => {
        if (disposed) fn();
        else unlisten = fn;
      })
      .catch(() => {
        // Ignore if drag-drop listener is unavailable in preview
      });

    return () => {
      disposed = true;
      if (unlisten) unlisten();
    };
  }, [disabled, locale, onSourceChange, onError]);

  const handlePickSource = async (file = false) => {
    try {
      const picked = file
        ? await pickSourceFile(t.fileBtn)
        : await pickFolder(t.browseBtn);
      if (picked) onSourceChange(picked);
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    }
  };

  const handlePickOutput = async () => {
    try {
      const picked = await pickFolder(t.outputPathLabel);
      if (picked) onOutputChange(picked);
    } catch (err) {
      onError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-100">
          <FolderOpen className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {t.step1Title}
        </h2>
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
          <ShieldCheck className="h-3.5 w-3.5" />
          {t.readonlyBadge}
        </span>
      </div>

      {(!sourceDir || isDragging) && (
        <button
          type="button"
          disabled={disabled}
          onClick={() => handlePickSource()}
          className={`flex w-full cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed px-4 py-4 text-center transition ${
            isDragging
              ? "border-indigo-500 bg-indigo-50/70 dark:border-indigo-400 dark:bg-indigo-950/40"
              : "border-slate-300 bg-slate-50/70 hover:border-indigo-400 hover:bg-indigo-50/30 dark:border-slate-700 dark:bg-slate-800/50 dark:hover:border-indigo-500 dark:hover:bg-indigo-950/20"
          } ${disabled ? "pointer-events-none opacity-60" : ""}`}
        >
          <Upload className="mb-2 h-6 w-6 text-indigo-500 dark:text-indigo-400" />
          <p className="text-sm font-medium text-slate-700 dark:text-slate-200">
            {t.dropHintTitle}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {t.dropHintSub}
          </p>
        </button>
      )}

      <div className="mt-3 grid gap-3 sm:grid-cols-[1.2fr_1fr]">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
            {t.sourcePathLabel}
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              value={sourceDir}
              disabled={disabled}
              onChange={(e) => onSourceChange(e.target.value)}
              aria-label={t.sourcePathLabel}
              placeholder={t.sourcePathLabel}
              className="min-w-0 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:focus:ring-indigo-950"
            />
            <button
              type="button"
              disabled={disabled}
              onClick={() => handlePickSource(true)}
              className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {t.fileBtn}
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={() => handlePickSource()}
              className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {t.browseBtn}
            </button>
          </div>
        </div>

        <div>
          <label className="mb-1 flex items-center gap-1 text-xs font-medium text-slate-600 dark:text-slate-300">
            <FolderOutput className="h-3.5 w-3.5 text-slate-400" />
            {t.outputPathLabel}
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              aria-label={t.outputPathLabel}
              value={outputDir}
              disabled={disabled}
              onChange={(e) => onOutputChange(e.target.value)}
              placeholder={t.outputAutoPlaceholder}
              className="min-w-0 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:focus:ring-indigo-950"
            />
            <button
              type="button"
              disabled={disabled}
              onClick={handlePickOutput}
              className="shrink-0 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {t.chooseBtn}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
