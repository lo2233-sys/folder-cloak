import { useEffect, useState } from "react";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { File, FolderOpen, FolderOutput, FileText, X } from "lucide-react";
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

  const zh = locale === "zh-CN";
  const selected = sourceDir.trim().split(/[\\/]/).filter(Boolean).at(-1);
  return (
    <section className={"drop-zone" + (isDragging ? " dragging" : "")}>
      <div className="file-surface">
        <div className="paper-icon" aria-hidden="true">
          <div />
          <div>
            <span />
            <span />
            <span />
            <span />
            <span />
          </div>
        </div>
        <h2>{selected || (zh ? "拖入文件或文件夹" : t.step1Title)}</h2>
        {selected ? (
          <div className="file-line">
            <FileText size={15} />
            <span title={sourceDir}>{sourceDir}</span>
            <button
              title={zh ? "移除选择" : "Clear selection"}
              className="icon-button"
              onClick={() => onSourceChange("")}
            >
              <X size={15} />
            </button>
          </div>
        ) : (
          <p>{t.dropHintSub}</p>
        )}
        <div className="picker-row">
          <button
            className="tool-button"
            disabled={disabled}
            onClick={() => handlePickSource(true)}
          >
            <File size={16} />
            {zh ? "选择文件" : t.fileBtn}
          </button>
          <button
            className="tool-button"
            disabled={disabled}
            onClick={() => handlePickSource()}
          >
            <FolderOpen size={17} />
            {zh ? "选择文件夹" : t.browseBtn}
          </button>
        </div>
        <details className="paste-path">
          <summary>{zh ? "输入路径" : "Enter a path"}</summary>
          <input
            type="text"
            value={sourceDir}
            disabled={disabled}
            spellCheck={false}
            onChange={(e) => onSourceChange(e.target.value)}
            aria-label={t.sourcePathLabel}
            placeholder={t.sourcePathLabel}
          />
        </details>
      </div>
      <div className="output-line">
        <FolderOutput size={16} />
        <span>{zh ? "副本位置" : t.outputPathLabel}</span>
        <input
          type="text"
          aria-label={t.outputPathLabel}
          spellCheck={false}
          value={outputDir}
          disabled={disabled}
          onChange={(e) => onOutputChange(e.target.value)}
          placeholder={zh ? "在原件旁新建文件夹" : t.outputAutoPlaceholder}
        />
        <button
          className="text-button"
          disabled={disabled}
          onClick={handlePickOutput}
        >
          {t.chooseBtn}
        </button>
      </div>
    </section>
  );
}
