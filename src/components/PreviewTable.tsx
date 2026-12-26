import { AlertTriangle, FileText, Folder, SearchCheck } from "lucide-react";
import { useSettings } from "../contexts/SettingsContext";
import { isExcluded } from "../lib/privacy";
import type { ScanResult } from "../types/engine";

interface PreviewTableProps {
  scanResult: ScanResult;
  excludedPaths: Set<string>;
  disabled?: boolean;
  onToggleExclude: (relPath: string) => void;
}

export function PreviewTable({
  scanResult,
  excludedPaths,
  disabled,
  onToggleExclude,
}: PreviewTableProps) {
  const { t, locale } = useSettings();
  const zh = locale === "zh-CN";
  const { summary, dirs, files } = scanResult;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800 dark:text-slate-100">
          <SearchCheck className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
          {t.step3Title}
        </h2>
        <div className="flex flex-wrap gap-2 text-xs">
          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
            {t.dirsToRename}
            {summary.dirs_to_rename} / {summary.total_dirs_scanned}
          </span>
          <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 font-medium text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
            {t.filesWithHits}
            {summary.files_with_hits} / {summary.total_files_scanned}
          </span>
          {summary.total_warnings > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 font-medium text-amber-700 dark:bg-amber-950/60 dark:text-amber-300">
              <AlertTriangle className="h-3.5 w-3.5" />
              {t.warningsCount}
              {summary.total_warnings}
            </span>
          )}
        </div>
      </div>

      {(dirs.length > 0 || files.length > 0) && (
        <p
          className={
            excludedPaths.size
              ? "mb-3 text-xs font-medium text-amber-700 dark:text-amber-300"
              : "mb-3 text-xs text-slate-500 dark:text-slate-400"
          }
        >
          {zh
            ? "取消勾选的文件和目录仍会原样复制到输出目录，内部内容不会脱敏。"
            : "Unchecked items are copied unchanged, including their contents."}
        </p>
      )}
      <div className="max-h-72 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-700">
        <table className="w-full table-fixed text-left text-xs">
          <thead className="sticky top-0 bg-slate-50 text-slate-500 dark:bg-slate-800 dark:text-slate-400">
            <tr>
              <th className="w-16 whitespace-nowrap px-3 py-2 text-center font-medium">
                {t.colRun}
              </th>
              <th className="w-[37%] px-3 py-2 font-medium">
                {t.colPathPreview}
              </th>
              <th className="px-3 py-2 font-medium">{t.colHitsWarnings}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {dirs.map((d) => {
              const checked = !isExcluded(d.path, excludedPaths);
              const parentSkipped = !checked && !excludedPaths.has(d.path);
              return (
                <tr
                  key={`dir:${d.path}`}
                  className={
                    checked
                      ? "hover:bg-slate-50/70 dark:hover:bg-slate-800/40"
                      : "bg-slate-50/50 opacity-50 dark:bg-slate-800/30"
                  }
                >
                  <td className="px-3 py-2 text-center">
                    <input
                      type="checkbox"
                      disabled={disabled || parentSkipped}
                      aria-label={d.path}
                      checked={checked}
                      onChange={() => onToggleExclude(d.path)}
                      className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-1.5 font-medium text-slate-700 dark:text-slate-200">
                      <Folder className="h-3.5 w-3.5 shrink-0 text-amber-500" />
                      <span className="truncate">{d.path}</span>
                    </div>
                    {d.original_name !== d.proposed_name && (
                      <div className="mt-0.5 text-[11px] text-indigo-600 dark:text-indigo-400">
                        {t.dirRenamePrefix}
                        {d.original_name} → {d.proposed_name}
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2 text-slate-500 dark:text-slate-400">
                    {t.dirNameHit}
                  </td>
                </tr>
              );
            })}

            {files.map((f) => {
              const checked = !isExcluded(f.path, excludedPaths);
              const parentSkipped = !checked && !excludedPaths.has(f.path);
              const contentHitEntries = Object.entries(f.content_hits);
              return (
                <tr
                  key={`file:${f.path}`}
                  className={
                    checked
                      ? "hover:bg-slate-50/70 dark:hover:bg-slate-800/40"
                      : "bg-slate-50/50 opacity-50 dark:bg-slate-800/30"
                  }
                >
                  <td className="px-3 py-2 text-center align-top">
                    <input
                      type="checkbox"
                      disabled={disabled || parentSkipped}
                      aria-label={f.path}
                      checked={checked}
                      onChange={() => onToggleExclude(f.path)}
                      className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                    />
                  </td>
                  <td className="px-3 py-2 align-top">
                    <div className="flex items-center gap-1.5 font-medium text-slate-800 dark:text-slate-200">
                      <FileText className="h-3.5 w-3.5 shrink-0 text-indigo-500 dark:text-indigo-400" />
                      <span className="break-all">{f.path}</span>
                    </div>
                    {f.name_changed && (
                      <div className="mt-0.5 text-[11px] text-indigo-600 dark:text-indigo-400">
                        {t.fileRenamePrefix}
                        {f.original_name} → {f.proposed_name}
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2 align-top">
                    <div className="flex flex-wrap gap-1">
                      {!!f.auto_entity_count && (
                        <span className="font-medium text-indigo-700 dark:text-indigo-300">
                          {zh
                            ? `识别到 ${f.auto_entity_count} 项`
                            : `${f.auto_entity_count} detected`}
                        </span>
                      )}
                      {!!f.column_count && (
                        <span>
                          {zh
                            ? `表格 ${f.column_count} 列`
                            : `${f.column_count} columns`}
                        </span>
                      )}
                      {contentHitEntries.map(([term, count]) => (
                        <span
                          key={term}
                          className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                        >
                          {term} ×{count}
                        </span>
                      ))}
                      {contentHitEntries.length === 0 &&
                        !f.auto_entity_count &&
                        !f.column_count &&
                        !f.warnings.length && (
                          <span className="text-[11px] text-slate-400 dark:text-slate-500">
                            {t.noContentHit}
                          </span>
                        )}
                    </div>
                    {f.warnings.map((w, idx) => (
                      <div
                        key={idx}
                        className="mt-1.5 flex items-start gap-1 break-all rounded-md bg-amber-50 px-2 py-1 text-[11px] text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                      >
                        <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                        <span>{w.message}</span>
                      </div>
                    ))}
                  </td>
                </tr>
              );
            })}

            {dirs.length === 0 && files.length === 0 && (
              <tr>
                <td
                  colSpan={3}
                  className="px-3 py-6 text-center text-xs text-slate-400 dark:text-slate-500"
                >
                  {t.noScanHits}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
