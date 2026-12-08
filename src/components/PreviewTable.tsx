import { AlertTriangle, FileText, Folder, SearchCheck } from "lucide-react";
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
  const { summary, dirs, files } = scanResult;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <SearchCheck className="h-4 w-4 text-indigo-600" />
          3. Dry-Run 扫描预览（取消勾选可排除误报项）
        </h2>
        <div className="flex flex-wrap gap-2 text-xs">
          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-slate-700">
            目录待改名：{summary.dirs_to_rename} / {summary.total_dirs_scanned}
          </span>
          <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 font-medium text-indigo-700">
            命中文件：{summary.files_with_hits} / {summary.total_files_scanned}
          </span>
          {summary.total_warnings > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 font-medium text-amber-700">
              <AlertTriangle className="h-3.5 w-3.5" />
              警告：{summary.total_warnings}
            </span>
          )}
        </div>
      </div>

      <div className="max-h-72 overflow-y-auto rounded-xl border border-slate-200">
        <table className="w-full text-left text-xs">
          <thead className="sticky top-0 bg-slate-50 text-slate-500">
            <tr>
              <th className="w-10 px-3 py-2 text-center font-medium">执行</th>
              <th className="px-3 py-2 font-medium">相对路径与重命名预览</th>
              <th className="px-3 py-2 font-medium">正文命中 / 提示</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {dirs.map((d) => {
              const checked = !excludedPaths.has(d.path);
              return (
                <tr
                  key={`dir:${d.path}`}
                  className={checked ? "hover:bg-slate-50/70" : "bg-slate-50/50 opacity-50"}
                >
                  <td className="px-3 py-2 text-center">
                    <input
                      type="checkbox"
                      disabled={disabled}
                      checked={checked}
                      onChange={() => onToggleExclude(d.path)}
                      className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-1.5 font-medium text-slate-700">
                      <Folder className="h-3.5 w-3.5 shrink-0 text-amber-500" />
                      <span className="truncate">{d.path}</span>
                    </div>
                    <div className="mt-0.5 text-[11px] text-indigo-600">
                      目录改名：{d.original_name} → {d.proposed_name}
                    </div>
                  </td>
                  <td className="px-3 py-2 text-slate-500">目录名命中</td>
                </tr>
              );
            })}

            {files.map((f) => {
              const checked = !excludedPaths.has(f.path);
              const contentHitEntries = Object.entries(f.content_hits);
              return (
                <tr
                  key={`file:${f.path}`}
                  className={checked ? "hover:bg-slate-50/70" : "bg-slate-50/50 opacity-50"}
                >
                  <td className="px-3 py-2 text-center align-top">
                    <input
                      type="checkbox"
                      disabled={disabled}
                      checked={checked}
                      onChange={() => onToggleExclude(f.path)}
                      className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                    />
                  </td>
                  <td className="px-3 py-2 align-top">
                    <div className="flex items-center gap-1.5 font-medium text-slate-800">
                      <FileText className="h-3.5 w-3.5 shrink-0 text-indigo-500" />
                      <span className="break-all">{f.path}</span>
                    </div>
                    {f.name_changed && (
                      <div className="mt-0.5 text-[11px] text-indigo-600">
                        文件改名：{f.original_name} → {f.proposed_name}
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2 align-top">
                    <div className="flex flex-wrap gap-1">
                      {contentHitEntries.map(([term, count]) => (
                        <span
                          key={term}
                          className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700"
                        >
                          {term} ×{count}
                        </span>
                      ))}
                      {contentHitEntries.length === 0 && (
                        <span className="text-[11px] text-slate-400">
                          无正文命中
                        </span>
                      )}
                    </div>
                    {f.warnings.map((w, idx) => (
                      <div
                        key={idx}
                        className="mt-1.5 flex items-start gap-1 rounded-md bg-amber-50 px-2 py-1 text-[11px] text-amber-800"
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
                  className="px-3 py-6 text-center text-xs text-slate-400"
                >
                  未扫描到任何匹配的目录、文件名或敏感词内容
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
