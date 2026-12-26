import {
  CheckCircle2,
  CircleAlert,
  FolderOpen,
  ArrowLeft,
  FilePlus2,
} from "lucide-react";
import type { ApplyResult, EngineWarning } from "../types/engine";
import { useSettings } from "../contexts/SettingsContext";
import { openInFileManager } from "../lib/sidecar";

export function Warnings({ items }: { items: EngineWarning[] }) {
  const zh = useSettings().locale === "zh-CN";
  const groups = new Map<string, EngineWarning[]>();
  for (const w of items) {
    if (
      w.code === "legacy_office_converted" ||
      w.code === "legacy_office_will_convert"
    )
      continue;
    const group = groups.get(w.code) ?? [];
    group.push(w);
    groups.set(w.code, group);
  }
  if (!groups.size) return null;
  const names: Record<string, string> = {
    office_embedded_review: zh
      ? "文档中的内嵌图片和对象需单独核对"
      : "Review embedded content",
    pdf_ocr_review: zh
      ? "请核对扫描图片中的文字和遮盖范围"
      : "Check text recognized from images",
    pdf_ocr_empty: zh ? "图片中未读到文字" : "No text recognized in images",
    pdf_ocr_unavailable: zh
      ? "系统无法识别图片中的文字"
      : "Offline OCR unavailable",
    unsupported_file_unscanned: zh
      ? "不支持正文处理的文件会原样复制"
      : "Unsupported files copied unchanged",
    excluded_file_unmodified: zh
      ? "未勾选的文件已原样复制"
      : "Unchecked files copied unchanged",
  };
  return (
    <div className="warning-groups">
      {Array.from(groups.entries()).map(([code, list]) => (
        <details key={code}>
          <summary>
            <CircleAlert size={16} />
            <span>{names[code] ?? list[0].message}</span>
            <b>{list.length}</b>
          </summary>
          <ul>
            {list.map((w, i) => (
              <li key={i}>
                {w.path} {w.message}
              </li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}

export function RunSummary({
  result,
  back,
  start,
}: {
  result: ApplyResult;
  back: () => void;
  start: () => void;
}) {
  const { t, locale } = useSettings();
  const zh = locale === "zh-CN";
  const stats = result.stats;
  const warnings = result.warnings.filter(
    (w) => w.code !== "legacy_office_converted",
  );
  const n = Object.values(stats.content_hits_by_rule).reduce(
    (a, b) => a + b,
    0,
  );
  return (
    <main className="summary-page">
      <section className="result-space">
        <CheckCircle2 size={32} color="var(--key)" />
        <h1>{t.applyDoneTitle}</h1>
        <p>
          {zh
            ? `共处理 ${stats.files_processed} 份文件，正文替换 ${n} 处，表格处理 ${stats.table_cells_masked ?? 0} 格，重命名 ${stats.items_renamed} 处。`
            : `${stats.files_processed} files processed, ${n} text replacements, ${stats.table_cells_masked ?? 0} cells and ${stats.items_renamed} renames.`}
        </p>
        <div className="result-path">
          <div>
            <strong>{zh ? "副本位置" : "Output folder"}</strong>
            <span>{result.output_dir}</span>
          </div>
          <button
            className="tool-button primary"
            onClick={() => openInFileManager(result.output_dir)}
          >
            <FolderOpen size={17} />
            {t.openOutputDir}
          </button>
        </div>
        <div className="map-line">
          <strong>
            {zh ? "还原对照表，请留在本机" : "Keep the mapping file private"}
          </strong>
          <p>{result.map_path}</p>
        </div>
        <h3>
          {warnings.length
            ? zh
              ? "外发前请核对"
              : "Review before sharing"
            : zh
              ? "请在外发前抽查副本"
              : "Check the copy before sharing"}
        </h3>
        <Warnings items={warnings} />
        <div className="after-actions">
          <button className="text-button" onClick={back}>
            <ArrowLeft size={16} />
            {zh ? "返回核对" : "Back to review"}
          </button>
          <button className="tool-button" onClick={start}>
            <FilePlus2 size={16} />
            {zh ? "处理其他文件" : "Start another task"}
          </button>
        </div>
      </section>
    </main>
  );
}
