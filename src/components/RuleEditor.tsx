import { useRef } from "react";
import { FileUp, Plus, SlidersHorizontal, Trash2 } from "lucide-react";
import type { ReplacementRule, TaskOptions } from "../types/engine";

interface RuleEditorProps {
  rules: ReplacementRule[];
  options: TaskOptions;
  disabled?: boolean;
  onRulesChange: (rules: ReplacementRule[]) => void;
  onOptionsChange: (options: TaskOptions) => void;
  onError: (msg: string) => void;
}

function createRule(find = "", replace = ""): ReplacementRule {
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    find,
    replace,
  };
}

export function RuleEditor({
  rules,
  options,
  disabled,
  onRulesChange,
  onOptionsChange,
  onError,
}: RuleEditorProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleAddRule = () => {
    onRulesChange([...rules, createRule()]);
  };

  const handleUpdateRule = (
    id: string,
    field: "find" | "replace",
    value: string,
  ) => {
    onRulesChange(
      rules.map((r) => (r.id === id ? { ...r, [field]: value } : r)),
    );
  };

  const handleRemoveRule = (id: string) => {
    onRulesChange(rules.filter((r) => r.id !== id));
  };

  const handleImportFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    try {
      const text = await file.text();
      const imported: ReplacementRule[] = [];

      if (file.name.toLowerCase().endsWith(".json")) {
        const parsed = JSON.parse(text);
        const list = Array.isArray(parsed) ? parsed : parsed.rules;
        if (!Array.isArray(list)) {
          throw new Error("JSON 需为规则数组或包含 rules 字段");
        }
        for (const item of list) {
          if (item && typeof item.find === "string" && item.find.trim()) {
            imported.push(createRule(item.find, String(item.replace ?? "")));
          }
        }
      } else {
        // CSV / TSV: each line `find,replace` or `find\treplace`
        for (const rawLine of text.split(/\r?\n/)) {
          const line = rawLine.trim();
          if (!line || line.startsWith("#")) continue;
          const sep = line.includes("\t") ? "\t" : ",";
          const idx = line.indexOf(sep);
          if (idx === -1) continue;
          const find = line.slice(0, idx).trim().replace(/^"|"$/g, "");
          const replace = line.slice(idx + 1).trim().replace(/^"|"$/g, "");
          if (find && find.toLowerCase() !== "find") {
            imported.push(createRule(find, replace));
          }
        }
      }

      if (imported.length === 0) {
        onError("未在导入文件中解析到有效替换规则");
        return;
      }
      onRulesChange([...rules.filter((r) => r.find.trim()), ...imported]);
    } catch (err) {
      onError(err instanceof Error ? `导入词表失败：${err.message}` : "导入词表失败");
    }
  };

  const toggleOption = (key: keyof TaskOptions) => {
    onOptionsChange({
      ...options,
      [key]: !options[key],
    });
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <SlidersHorizontal className="h-4 w-4 text-indigo-600" />
          2. 敏感词替换表与脱敏开关
        </h2>
        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept=".json,.csv,.tsv,.txt"
            className="hidden"
            onChange={handleImportFile}
          />
          <button
            type="button"
            disabled={disabled}
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <FileUp className="h-3.5 w-3.5" />
            导入 CSV / JSON
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={handleAddRule}
            className="inline-flex items-center gap-1 rounded-lg bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
          >
            <Plus className="h-3.5 w-3.5" />
            新增规则
          </button>
        </div>
      </div>

      <div className="max-h-56 overflow-y-auto rounded-xl border border-slate-200">
        <table className="w-full text-left text-xs">
          <thead className="sticky top-0 bg-slate-50 text-slate-500">
            <tr>
              <th className="px-3 py-2 font-medium">敏感词（查找）</th>
              <th className="px-3 py-2 font-medium">替换为（脱敏词）</th>
              <th className="w-12 px-2 py-2 text-center font-medium">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rules.map((rule) => (
              <tr key={rule.id} className="hover:bg-slate-50/60">
                <td className="px-2 py-1.5">
                  <input
                    type="text"
                    disabled={disabled}
                    value={rule.find}
                    onChange={(e) =>
                      handleUpdateRule(rule.id, "find", e.target.value)
                    }
                    placeholder="例如：星辰科技有限公司"
                    className="w-full rounded-md border border-slate-200 px-2.5 py-1 text-xs outline-none focus:border-indigo-500"
                  />
                </td>
                <td className="px-2 py-1.5">
                  <input
                    type="text"
                    disabled={disabled}
                    value={rule.replace}
                    onChange={(e) =>
                      handleUpdateRule(rule.id, "replace", e.target.value)
                    }
                    placeholder="例如：主体甲"
                    className="w-full rounded-md border border-slate-200 px-2.5 py-1 text-xs outline-none focus:border-indigo-500"
                  />
                </td>
                <td className="px-2 py-1.5 text-center">
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => handleRemoveRule(rule.id)}
                    className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-40"
                    title="删除规则"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </td>
              </tr>
            ))}
            {rules.length === 0 && (
              <tr>
                <td
                  colSpan={3}
                  className="px-3 py-5 text-center text-xs text-slate-400"
                >
                  暂无替换规则，点击「新增规则」或开启下方「匿名编号模式」
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3">
        {(
          [
            ["rename_files", "修改文件名"],
            ["rename_dirs", "修改子文件夹名"],
            ["replace_content", "替换文档内部文字"],
            ["clear_metadata", "清空作者等元数据"],
            ["case_sensitive", "英文区分大小写"],
            ["anonymous_mode", "匿名编号模式 (File_001)"],
          ] as Array<[keyof TaskOptions, string]>
        ).map(([key, label]) => (
          <label
            key={key}
            className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs text-slate-700 hover:border-indigo-300"
          >
            <input
              type="checkbox"
              disabled={disabled}
              checked={Boolean(options[key])}
              onChange={() => toggleOption(key)}
              className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            />
            <span>{label}</span>
          </label>
        ))}
      </div>
    </section>
  );
}
