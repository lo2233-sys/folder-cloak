# Folder Cloak

**100% 离线运行的跨平台文档与文件夹批量脱敏工具（macOS / Windows）**

基于 **Tauri v2 + React/TypeScript + Python CLI Sidecar** 架构，专为合同审查、招投标、尽职调查、AI 辅助分析前的本地隐私脱敏场景设计。所有文件解析与替换全程在本地完成，不上传任何数据，不覆盖原始目录，并支持基于映射表的一键还原。

---

## 核心特性

- **原目录零修改保证**：`apply` 严格复制到新目录（默认同级 `原目录_masked`）后再执行脱敏，代码层拦截向原目录或其子目录写入；自动生成 `cloak_map.json` 记录完整新旧路径与替换规则。
- **嵌套中文目录与文件名脱敏**：支持多组「查找词 → 替换词」替换（长词优先、单趟无级联）以及「匿名编号模式（`File_001` / `Dir_001`）」，严格按自底向上（`topdown=False`）重命名避免路径失效。
- **主流办公与纯文本文档深度处理**：
  - **Word (`.docx`)**：跨 Run 断字原地替换，保留加粗/斜体/字号等排版样式，覆盖正文、嵌套表格、各节页眉页脚与文本框。
  - **Excel (`.xlsx` / `.xlsm`)**：替换纯字符串单元格与工作表名（自动规避非法字符与 31 字符上限），`.xlsm` 保留原有 VBA 宏；自动保护 `=` 开头的公式单元格并在扫描报告中给出告警。
  - **PowerPoint (`.pptx`)**：跨 Run 替换文本框、表格、递归组合形状（`GroupShape`）与演讲者备注（`notes_slide`）。
  - **PDF (`.pdf`)**：通过 PyMuPDF `add_redact_annot` + `apply_redactions` + `garbage=4, clean=True` 执行底层字符物理擦除（防复制/防全文检索残留），支持长短词重叠遮罩去重，并自动标记低文本页为「疑似扫描件需人工复核」。
  - **纯文本类 (`.md` / `.txt` / `.csv` / `.tsv` / `.json` / `.yaml` / `.xml` / `.html` / `.log` 等)**：自动识别并保留 UTF-8 / UTF-8 BOM / GB18030(GBK) / UTF-16 编码，100% 支持还原。
  - **旧版 97–2003 Office & WPS 格式 (`.doc` / `.xls` / `.ppt` / `.wps` / `.et` / `.dps`) 自动转新版**：在安全复制出的输出目录中，自动调用本机 LibreOffice、macOS 内置 `textutil`（`.doc`）或 Windows Microsoft Office / **WPS Office COM（`KWPS`/`KET`/`KWPP`）** 将旧格式转为 `.docx` / `.xlsx` / `.pptx` 后直接脱敏，并清理未脱敏的旧副本（原目录零改动）。
- **文档元数据清理**：同步清空 Office（author / last_modified_by / comments 等）与 PDF（Info 字典 + XMP）中的作者与软件痕迹。
- **Dry-Run 预览与误报排除**：先扫描命中项、公式告警与扫描件提示，支持在表格中取消勾选误报项后再正式执行。
- **一键还原**：导入 `cloak_map.json` 按操作逆序 100% 还原目录结构与文件名，并支持同步还原可逆的 Word / Excel / PPT 文本内容。

## 工程架构

采用 **任务式 CLI Sidecar + JSON 文件传参 + JSON Lines 实时流**（而非 Python 常驻 HTTP 服务），任务结束进程自然退出，彻底避免 PyInstaller 僵尸进程与端口占用问题：

```text
folder-cloak/
├── src/                         # 前端界面 (React 19 + TypeScript + Tailwind v4)
│   ├── components/
│   │   ├── DropZone.tsx         # 原生文件夹拖拽与目录选择器
│   │   ├── RuleEditor.tsx       # 敏感词替换表、CSV/JSON 导入与 6 项独立开关
│   │   ├── PreviewTable.tsx     # Dry-Run 预览表与误报取消勾选
│   │   ├── ProgressBar.tsx      # JSON Lines 实时进度条与告警流
│   │   └── RestorePanel.tsx     # 导入 cloak_map.json 一键还原
│   └── lib/sidecar.ts           # Tauri invoke / listen / dialog 封装
├── src-tauri/                   # Tauri v2 桌面壳子 (Rust)
│   ├── src/lib.rs               # 调度 Sidecar、临时 task.json 传参、转发 stdout 流事件
│   ├── capabilities/default.json # shell:allow-spawn 与 dialog 权限声明
│   ├── binaries/                # PyInstaller 单文件 Sidecar 存放目录
│   └── tauri.conf.json          # externalBin 与窗口配置
├── engine/                      # 独立 Python 3.11+ 处理内核
│   ├── cli.py                   # scan / apply / restore 子命令入口
│   ├── sidecar_entry.py         # PyInstaller 打包入口
│   ├── scanner.py               # 递归扫描与 Dry-Run 统计
│   ├── renamer.py               # 安全复制、自底向上重命名、映射表与还原
│   ├── metadata.py              # 四类文档元数据清理
│   ├── handlers/                # docx / xlsx / pptx / pdf 格式处理器
│   └── tests/test_end_to_end.py # 自动生成夹具的端到端 pytest 验证
├── scripts/build_sidecar.py     # Win + Mac 通用 PyInstaller 打包与清缓存脚本
└── .github/workflows/build.yml  # GitHub Actions 双端自动构建与 Release 流水线
```

## 快速开始（本地开发）

### 环境要求

- Python 3.11+
- Node.js 20+
- Rust 稳定版（[rustup](https://rustup.rs)）

### 1. 初始化 Python 引擎并运行测试

```bash
python3.12 -m venv engine/.venv
engine/.venv/bin/pip install -r engine/requirements.txt
engine/.venv/bin/pytest -v engine/tests/test_end_to_end.py
```

### 2. 启动 Tauri v2 桌面端调试

本地开发模式下，Rust 壳子会自动直连 `engine/.venv/bin/python -m engine.cli`，修改 Python 代码无需重新打包 PyInstaller：

```bash
npm install
npm run tauri dev
```

*(首次在 macOS/Windows 运行 `tauri dev` 前，确保 `src-tauri/binaries/` 下存在与当前平台三元组匹配的占位或已编译 Sidecar 文件，或直接运行 `npm run build:sidecar` 生成。)*

## 纯命令行（CLI）用法

Python 引擎也可脱离桌面界面独立运行，所有进度与结果按 JSON Lines（每行一个 JSON 对象）输出到 stdout：

```bash
cp task.example.json task.json

# 1. Dry-Run 扫描预览
engine/.venv/bin/python -m engine.cli scan --config task.json

# 2. 安全复制并脱敏（生成输出目录与 cloak_map.json）
engine/.venv/bin/python -m engine.cli apply --config task.json

# 3. 按映射表还原
engine/.venv/bin/python -m engine.cli restore --map masked_dir/cloak_map.json --target restored_dir
```

## 打包与双端发布

### 本地打包（当前操作系统）

```bash
# 安装 PyInstaller（仅首次）
engine/.venv/bin/pip install pyinstaller

# 一键编译 Sidecar、清理旧缓存并打包桌面安装包
npm run build:app
```

- macOS 产物位于 `src-tauri/target/release/bundle/dmg/` 与 `macos/`
- Windows 产物位于 `src-tauri/target/release/bundle/msi/` 与 `nsis/`

### GitHub Actions 自动构建（macOS + Windows）

仓库已内置 `.github/workflows/build.yml`：

- **手动触发**：进入 GitHub 仓库的 **Actions → Build & Release Folder Cloak → Run workflow**，即可同时构建并下载 macOS (Apple Silicon) `.dmg` 与 Windows (x64) `.msi`/`.exe`。
- **发版触发**：推送 `v*` 标签（如 `git tag v0.1.0 && git push origin v0.1.0`），构建完成后会自动将双端安装包上传到对应 GitHub Release。

## 许可证

[MIT License](./LICENSE)
