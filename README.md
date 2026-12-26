<div align="center">
  <img src="docs/app-icon.png" alt="Folder Cloak Logo" width="112" height="112" />
  <h1>Folder Cloak</h1>
  <p><strong>在本机查找文件中的敏感信息，核对后生成脱敏副本</strong></p>

  <p>
    <strong>简体中文</strong> ·
    <a href="./README.en.md">English</a> ·
    <a href="./README.ja.md">日本語</a> ·
    <a href="./README.ko.md">한국어</a> ·
    <a href="./README.es.md">Español</a> ·
    <a href="./README.fr.md">Français</a>
  </p>
</div>

---

## 怎样处理一份文件或整个目录？

1. 从 [Releases](../../releases) 安装。Apple 芯片的 Mac 选择 `.dmg` 或解压 `.zip`，64 位 Windows 选择 `.exe` 或 `.msi`。
2. 拖入一个文件或文件夹，勾选识别类型，点击 **扫描并核对**。只选一份 PDF 时，同目录的其他文件不会参与。需要提取专名时，打开「其他（站点、项目）」。它根据明确的名称字段、站点编号和专名结构提出候选，普通词不会仅因重复出现而被推荐。还可以补充手动规则，或导入 CSV、JSON 词表。
3. 在左侧勾选、搜索和修改替换内容。右侧显示 PDF 原页并高亮当前命中处，其他文档显示原文片段。下方可在同一个词的多处命中间跳转，核对页码、工作表、单元格和文件夹名。**待确认** 项默认不改。选好后点击 **生成脱敏副本**，打开副本核对。

识别和处理都在本机进行。文件夹默认生成 `原文件夹_masked`，单个文件默认放在同级 `File_masked` 文件夹内。已有同名输出时自动追加序号。扫描后如文件有变化，请重新扫描。

**外发前请注意**

- 同一条替换规则会作用于所有参与处理的文件。默认输出的文件夹名也会跟随替换，不改原件。点击「文件与表格」可核对表格列、文件范围和提示。取消勾选的文件或目录会原样复制到副本中，仍需检查。
- 图片和扫描件依赖系统的离线识别能力。Office 文档里的内嵌图片、旧图表对象和压缩包内部内容需要另行核对。请逐页复核提示，尤其是手写、模糊内容、下拉选项和附件。识别不到的内容可能保留原文。
- 还原对照表 `*_cloak_map.json` 包含原词，保存在输出目录之外，请勿外发。选择「映射还原」可恢复路径和可逆的文档替换。PDF 和图片上擦除的内容不能通过对照表恢复，请保留原件。

## 支持哪些文件？

- **文件夹名与所有文件名**：不管什么后缀的文件（图片、压缩包、代码、文档），名字全都能改，还支持“匿名编号模式”（直接改成 `File_001`、`Dir_001`）。
- **Word (`.docx`)**：改正文、表格、页眉、页脚、文本框，**不破坏原来的加粗、字体和排版**。
- **Excel (`.xlsx` / `.xlsm`)**：改单元格文字和工作表名，**自动保护公式不被改坏**，`.xlsm` 还能保留宏。
- **PPT (`.pptx`)**：改文本框、表格、组合框，也处理**演讲者备注**。
- **PDF (`.pdf`)** 可读取文字、表格、可填写的文本字段、批注、书签和链接。纯扫描页、混排页的图片会调用系统离线识别。选中后按位置擦除对应的底层文字或图像像素，文本字段同时处理现有值和默认值。
- **纯文本类**：`.txt`、`.md`、`.csv`、`.json`、`.yaml`、`.xml`、`.html`、`.log` 等，自动保留中文编码不乱码。
- **图片（`.png` / `.jpg` / `.jpeg` / `.webp` / `.bmp` / `.tiff`）**：内置系统原生离线 OCR（macOS Apple Vision / Windows OCR），先扫描预览命中词，再复制到新目录自动涂黑并替换文字，同时清理 EXIF 拍摄信息，原图毫发无损。
- **老版本 Office 与 WPS（`.doc` / `.xls` / `.ppt` / `.wps` / `.et` / `.dps`）**：不需要你手动一个个另存为，软件会自动在副本里转换成新版格式再脱敏（Windows 支持本机 Office / WPS / LibreOffice；macOS 的 `.doc` 开箱即用，其他旧格式装个免费的 LibreOffice 即可）。

---

<details>
<summary><strong>开发者与自行编译说明（普通用户可忽略）</strong></summary>

### 技术栈
Tauri v2 (Rust) + React 19 / TypeScript / Tailwind v4 + Python 3.11+ CLI Sidecar（JSON Lines 实时流通信，任务结束即退出，无常驻端口占用）。

### 本地开发
```bash
# 1. 初始化 Python 引擎并跑测试
python3.12 -m venv engine/.venv
engine/.venv/bin/pip install -r engine/requirements.txt
engine/.venv/bin/pytest -v engine/tests/

# 2. 启动桌面端热重载调试（直连 Python 源码，无需重编 PyInstaller）
npm install
npm run tauri dev
```

### 打包本机安装包
```bash
engine/.venv/bin/pip install pyinstaller
npm run build:app
```

</details>

## 开源协议

[MIT License](./LICENSE)
