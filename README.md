<div align="center">
  <img src="docs/app-icon.png" alt="Folder Cloak Logo" width="112" height="112" />
  <h1>Folder Cloak</h1>
  <p><strong>把文件夹和文档里的敏感词一键“打码”，100% 离线、安全不改原文件、还能一键还原</strong></p>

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

## 这个工具是干什么用的？

平时想把合同、财务报表、项目资料发给 **AI 分析**、发给**外部合作方**，或者做**案例分享**，但文件里到处都是公司名、客户姓名、项目代号、手机号，甚至连**文件夹名和文件名**里都带着敏感信息——一个个打开改太费劲，还容易漏掉页眉、表格、备注或 PDF 底层文字。

**Folder Cloak** 就是帮你干这件苦差事的：把整个文件夹拖进去，填好“想藏起来的词 → 替换成的代号”，点一下按钮，几秒钟就能把**所有子文件夹名、文件名、文档正文和作者信息**全部自动脱敏。

## 为什么可以放心用？

- **完全离线，绝不联网**：所有处理都在你自己的电脑里完成，没有任何文件会被上传到云端。
- **绝不覆盖原文件**：每次都会先把你的文件夹完整复制一份（默认叫 `原文件夹_masked`），只改副本，原件毫发无损。
- **支持先看再改（预览防误杀）**：先扫描一遍，告诉你哪些地方命中了敏感词、哪些 Excel 有公式、哪些 PDF 可能是扫描件；觉得某条不用改，取消勾选就行。
- **随时一键还原**：脱敏时会自动生成一份对照表 `cloak_map.json`。以后想恢复原名（比如把 AI 改完的文档拿回来还原），导入这张表点一下“一键还原”就能恢复原样。

## 支持哪些文件？

- **文件夹名与所有文件名**：不管什么后缀的文件（图片、压缩包、代码、文档），名字全都能改，还支持“匿名编号模式”（直接改成 `File_001`、`Dir_001`）。
- **Word (`.docx`)**：改正文、表格、页眉、页脚、文本框，**不破坏原来的加粗、字体和排版**。
- **Excel (`.xlsx` / `.xlsm`)**：改单元格文字和工作表名，**自动保护公式不被改坏**，`.xlsm` 还能保留宏。
- **PPT (`.pptx`)**：改文本框、表格、组合框，连**演讲者备注**也不会漏。
- **PDF (`.pdf`)**：不是简单画个黑框盖住，而是把底层文字**彻底抹掉**（别人复制或搜索都搜不到原词）；如果遇到纯图片扫描件，会自动提醒你人工核对。
- **纯文本类**：`.txt`、`.md`、`.csv`、`.json`、`.yaml`、`.xml`、`.html`、`.log` 等，自动保留中文编码不乱码。
- **图片（`.png` / `.jpg` / `.jpeg` / `.webp` / `.bmp` / `.tiff`）**：内置系统原生离线 OCR（macOS Apple Vision / Windows OCR），先扫描预览命中词，再复制到新目录自动涂黑并替换文字，同时清理 EXIF 拍摄信息，原图毫发无损。
- **老版本 Office 与 WPS（`.doc` / `.xls` / `.ppt` / `.wps` / `.et` / `.dps`）**：不需要你手动一个个另存为，软件会自动在副本里转换成新版格式再脱敏（Windows 支持本机 Office / WPS / LibreOffice；macOS 的 `.doc` 开箱即用，其他旧格式装个免费的 LibreOffice 即可）。

## 3 步快速上手

1. **下载安装包**：点击右侧 **[Releases](../../releases)**，Mac 选 `.dmg`，Windows 选 `.exe` 或 `.msi`，下载安装即可（免配环境）。
2. **拖入文件夹 & 填词表**：打开软件，把要处理的文件夹拖进去，填好替换词（比如 `星辰科技有限公司 → 主体甲`、`张三 → 人物A`），也可以直接导入 CSV/JSON 词表。
3. **预览并脱敏**：先点 **「Dry-Run 扫描预览」** 检查结果，确认无误后点 **「开始复制并脱敏」**；完成后直接点击「打开输出目录」查看脱敏结果。

需要还原时，切换到顶部 **「映射还原」** 标签页，选入 `cloak_map.json` 点一下「开始一键还原」即可。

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
engine/.venv/bin/pytest -v engine/tests/test_end_to_end.py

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
