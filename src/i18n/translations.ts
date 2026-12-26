export type SupportedLocale = "zh-CN" | "en" | "ja" | "ko" | "es" | "fr";
export type LanguagePreference = "auto" | SupportedLocale;

export const LOCALE_OPTIONS: Array<{ value: LanguagePreference; label: string }> = [
  { value: "auto", label: "Auto (System)" },
  { value: "zh-CN", label: "简体中文" },
  { value: "en", label: "English" },
  { value: "ja", label: "日本語" },
  { value: "ko", label: "한국어" },
  { value: "es", label: "Español" },
  { value: "fr", label: "Français" },
];

export interface Messages {
  appSubtitle: string;
  tabMask: string;
  tabRestore: string;
  tabSettings: string;
  browserPreviewBanner: string;

  // DropZone
  step1Title: string;
  readonlyBadge: string;
  dropHintTitle: string;
  dropHintSub: string;
  sourcePathLabel: string;
  outputPathLabel: string;
  outputAutoPlaceholder: string;
  browseBtn: string;
  fileBtn: string;
  chooseBtn: string;

  // RuleEditor
  step2Title: string;
  importCsvJson: string;
  addRule: string;
  colFind: string;
  colReplace: string;
  colAction: string;
  findPlaceholder: string;
  replacePlaceholder: string;
  deleteRule: string;
  optRenameFiles: string;
  optRenameDirs: string;
  optReplaceContent: string;
  optClearMetadata: string;
  optCaseSensitive: string;
  optAnonymousMode: string;

  // Actions & Results
  actionBarHint: string;
  btnDryRun: string;
  btnApply: string;
  errPickSourceFirst: string;
  applyDoneTitle: string;
  applyDoneStats: string;
  tableCellsMaskedStat: string;
  outputShareReadyLabel: string;
  outputNeedsReviewLabel: string;
  mapFileLabel: string;
  mapOutsideNote: string;
  preShareReviewTitle: string;
  openOutputDir: string;

  // PreviewTable
  step3Title: string;
  dirsToRename: string;
  filesWithHits: string;
  warningsCount: string;
  colRun: string;
  colPathPreview: string;
  colHitsWarnings: string;
  dirRenamePrefix: string;
  fileRenamePrefix: string;
  dirNameHit: string;
  noContentHit: string;
  noScanHits: string;

  // ProgressBar
  stageScan: string;
  stageCopy: string;
  stageContent: string;
  stageRename: string;
  stageRestoreNames: string;
  stageRestoreContent: string;
  stageInit: string;
  currentProcessing: string;

  // RestorePanel
  restoreTitle: string;
  restoreDesc: string;
  mapPathLabel: string;
  pickMapBtn: string;
  restoreTargetLabel: string;
  pickDirBtn: string;
  restoreContentCheck: string;
  btnStartRestore: string;
  errPickMapAndTarget: string;
  restoreDoneSummary: string;
  openDirBtn: string;

  // SettingsPanel
  settingsTitle: string;
  settingsSubtitle: string;
  appearanceSection: string;
  languageLabel: string;
  languageDesc: string;
  languageAutoLabel: string;
  themeLabel: string;
  themeDesc: string;
  themeSystem: string;
  themeAuto: string;
  themeLight: string;
  themeDark: string;
  themeAutoHint: string;

  workflowSection: string;
  outputSuffixLabel: string;
  outputSuffixDesc: string;
  anonFilePrefixLabel: string;
  anonDirPrefixLabel: string;
  autoOpenOutputLabel: string;
  autoOpenOutputDesc: string;
  rememberRulesLabel: string;
  rememberRulesDesc: string;

  advancedSection: string;
  scannedPdfThresholdLabel: string;
  scannedPdfThresholdDesc: string;
  pdfFallbackLabel: string;
  pdfFallbackDesc: string;

  aboutSection: string;
  aboutOfflineNote: string;
  resetDefaultsBtn: string;
  resetDoneToast: string;
}

const zhCN: Messages = {
  appSubtitle: "离线文档与文件夹批量脱敏工具 · 100% 本地运行",
  tabMask: "脱敏处理",
  tabRestore: "映射还原",
  tabSettings: "设置",
  browserPreviewBanner:
    "当前正在浏览器中预览界面；运行 npm run tauri dev 后即可使用原生文件夹拖拽、系统文件选择器与本地 Python Sidecar 引擎。",

  step1Title: "选择要处理的文件",
  readonlyBadge: "只读复制，绝不覆盖原目录",
  dropHintTitle: "拖入一个文件或文件夹，或点击选择文件夹",
  dropHintSub:
    "支持 Office、WPS、PDF、图片和文本文件",
  sourcePathLabel: "原文件或文件夹",
  outputPathLabel: "副本位置（留空时自动创建）",
  outputAutoPlaceholder: "自动生成",
  browseBtn: "文件夹",
  fileBtn: "文件",
  chooseBtn: "选择",

  step2Title: "手动替换与处理选项",
  importCsvJson: "导入 CSV / JSON",
  addRule: "新增规则",
  colFind: "敏感词（查找）",
  colReplace: "替换为（脱敏词）",
  colAction: "操作",
  findPlaceholder: "例如：星辰科技有限公司",
  replacePlaceholder: "例如：主体甲",
  deleteRule: "删除规则",
  optRenameFiles: "修改文件名",
  optRenameDirs: "修改子文件夹名",
  optReplaceContent: "替换文档和图片内容",
  optClearMetadata: "清理作者等信息",
  optCaseSensitive: "英文区分大小写",
  optAnonymousMode: "匿名编号",

  actionBarHint:
    "扫描只读取原件，核对后再生成副本。",
  btnDryRun: "扫描并核对",
  btnApply: "生成脱敏副本",
  errPickSourceFirst: "请先选择或拖入文件或文件夹",
  applyDoneTitle: "已生成副本",
  applyDoneStats:
    "处理文档 {processed} 份 · 修改 {modified} 份 · 清理元数据 {meta} 份 · 重命名路径 {renamed} 项",
  tableCellsMaskedStat: " · 表格列脱敏 {count} 格",
  outputShareReadyLabel: "脱敏输出目录（外发前建议抽检复核）：",
  outputNeedsReviewLabel: "输出目录（请先复核下方提示后再外发）：",
  mapFileLabel: "映射表：",
  mapOutsideNote: "（已保存在输出目录外，请留在本机勿外发）",
  preShareReviewTitle: "外发前请核对以下 {count} 处",
  openOutputDir: "打开输出目录",

  step3Title: "文件与处理范围",
  dirsToRename: "目录改名 ",
  filesWithHits: "涉及文件 ",
  warningsCount: "需核对 ",
  colRun: "处理",
  colPathPreview: "路径与手动改名预览",
  colHitsWarnings: "识别结果与提示",
  dirRenamePrefix: "目录改名：",
  fileRenamePrefix: "文件改名：",
  dirNameHit: "目录名命中",
  noContentHit: "仅改名",
  noScanHits: "当前范围内未找到匹配项，请检查识别类型或补充手动规则。",

  stageScan: "正在扫描",
  stageCopy: "安全复制原目录",
  stageContent: "处理文档内容与元数据",
  stageRename: "自底向上重命名",
  stageRestoreNames: "还原文件与目录名",
  stageRestoreContent: "还原 Office / 文本内容",
  stageInit: "正在初始化引擎",
  currentProcessing: "当前处理：",

  restoreTitle: "导入映射表一键还原",
  restoreDesc:
    "选择脱敏时生成的 cloak_map.json，按操作逆序完整还原目录结构与文件名；支持同步还原可逆的 Word / Excel / PPT / 纯文本内容。",
  mapPathLabel: "cloak_map.json 路径",
  pickMapBtn: "选择映射表",
  restoreTargetLabel:
    "还原输出目录（新建目录则自动复制后还原；指向已有脱敏目录则原地还原）",
  pickDirBtn: "选择目录",
  restoreContentCheck:
    "同时反向还原 Word / Excel / PPT / 文本内容（PDF 与图片像素打码不可逆）",
  btnStartRestore: "开始一键还原",
  errPickMapAndTarget: "请先选择 cloak_map.json 映射表和还原目标目录",
  restoreDoneSummary:
    "还原完成：已恢复 {paths} 个路径，还原 {files} 份可逆文档内容",
  openDirBtn: "打开目录",

  settingsTitle: "应用设置",
  settingsSubtitle: "个性化语言、深浅色外观、默认输出与脱敏引擎参数（自动保存在本机）",
  appearanceSection: "语言与外观",
  languageLabel: "界面语言",
  languageDesc: "默认自动匹配系统语言，切换后立即生效",
  languageAutoLabel: "跟随系统语言",
  themeLabel: "深浅色主题",
  themeDesc: "支持跟随系统、按昼夜自动切换或手动指定",
  themeSystem: "跟随系统",
  themeAuto: "自动（昼浅夜深）",
  themeLight: "浅色",
  themeDark: "深色",
  themeAutoHint: "自动模式：07:00–19:00 为浅色，19:00–07:00 自动切换深色",

  workflowSection: "输出与工作流",
  outputSuffixLabel: "默认输出目录后缀",
  outputSuffixDesc: "未手动指定输出目录时，自动在同级生成「原目录 + 后缀」",
  anonFilePrefixLabel: "匿名模式文件前缀",
  anonDirPrefixLabel: "匿名模式文件夹前缀",
  autoOpenOutputLabel: "脱敏完成后自动打开输出目录",
  autoOpenOutputDesc: "执行完成后自动唤起 Finder / 资源管理器查看结果",
  rememberRulesLabel: "记住上次使用的敏感词替换表",
  rememberRulesDesc: "重启软件后自动恢复你配置好的词表与开关（仅存本机）",

  advancedSection: "文档与 PDF 引擎参数",
  scannedPdfThresholdLabel: "疑似扫描件 PDF 判定阈值（字符数）",
  scannedPdfThresholdDesc: "单页可提取文字少于此字数时，扫描报告会提示人工复核",
  pdfFallbackLabel: "PDF 兜底遮罩字符",
  pdfFallbackDesc: "当 PDF 替换词无法用当前字体渲染时显示的备用字符",

  aboutSection: "关于 Folder Cloak",
  aboutOfflineNote: "版本 v{version} · 100% 本地离线运行 · 无遥测无上传",
  resetDefaultsBtn: "恢复默认设置",
  resetDoneToast: "已恢复默认设置",
};

const en: Messages = {
  appSubtitle: "Offline Batch Document & Folder Redaction · 100% Local",
  tabMask: "Redact",
  tabRestore: "Restore",
  tabSettings: "Settings",
  browserPreviewBanner:
    "Previewing in browser mode. Run `npm run tauri dev` to use native drag-and-drop, file dialogs, and the local Python Sidecar.",

  step1Title: "Choose what to redact",
  readonlyBadge: "Copy-first · Originals never modified",
  dropHintTitle: "Drop a file or folder, or click to browse folders",
  dropHintSub:
    "Supports Office / WPS / PDF / Markdown / TXT & Images (PNG/JPG offline OCR redaction)",
  sourcePathLabel: "File or folder",
  outputPathLabel: "Output folder (optional)",
  outputAutoPlaceholder: "Auto-generated",
  browseBtn: "Folder",
  fileBtn: "File",
  chooseBtn: "Choose",

  step2Title: "Manual rules and options",
  importCsvJson: "Import CSV / JSON",
  addRule: "Add Rule",
  colFind: "Sensitive Term (Find)",
  colReplace: "Replacement (Alias)",
  colAction: "Action",
  findPlaceholder: "e.g., Acme Corp LLC",
  replacePlaceholder: "e.g., Company_A",
  deleteRule: "Delete rule",
  optRenameFiles: "Rename files",
  optRenameDirs: "Rename subfolders",
  optReplaceContent: "Redact file contents",
  optClearMetadata: "Clear author metadata",
  optCaseSensitive: "Case-sensitive",
  optAnonymousMode: "Anonymous numbering",

  actionBarHint:
    "Scan first. Review matches before creating the copy.",
  btnDryRun: "Scan and review",
  btnApply: "Create redacted copy",
  errPickSourceFirst: "Choose a file or folder first.",
  applyDoneTitle: "Copy created",
  applyDoneStats:
    "Processed {processed} · Modified {modified} · Metadata cleared {meta} · Renamed {renamed}",
  tableCellsMaskedStat: " · Table cells masked {count}",
  outputShareReadyLabel: "Redacted output folder (spot-check before sharing): ",
  outputNeedsReviewLabel: "Output folder (review warnings below before sharing): ",
  mapFileLabel: "Mapping file: ",
  mapOutsideNote: " (stored outside output folder — keep local, do not share)",
  preShareReviewTitle: "Review before sharing ({count})",
  openOutputDir: "Open Output Folder",

  step3Title: "Files and scope",
  dirsToRename: "Folder renames ",
  filesWithHits: "Files listed ",
  warningsCount: "Review ",
  colRun: "Process",
  colPathPreview: "Path and manual rename preview",
  colHitsWarnings: "Findings and warnings",
  dirRenamePrefix: "Folder: ",
  fileRenamePrefix: "File: ",
  dirNameHit: "Folder name matched",
  noContentHit: "Rename only",
  noScanHits: "No matches in the current scope. Check the selected categories or add a manual rule.",

  stageScan: "Scanning",
  stageCopy: "Copying Source Safely",
  stageContent: "Processing Documents & Metadata",
  stageRename: "Bottom-Up Renaming",
  stageRestoreNames: "Restoring Names",
  stageRestoreContent: "Restoring Reversible Text",
  stageInit: "Initializing Engine",
  currentProcessing: "Current: ",

  restoreTitle: "One-Click Restore from Mapping",
  restoreDesc:
    "Select cloak_map.json generated during redaction to restore original folder structure, filenames, and reversible Office / plain-text contents.",
  mapPathLabel: "cloak_map.json Path",
  pickMapBtn: "Select Map",
  restoreTargetLabel:
    "Restore Destination (new folder copies first; existing masked folder restores in-place)",
  pickDirBtn: "Select Folder",
  restoreContentCheck:
    "Also reverse-replace Word / Excel / PPT / text contents (PDF & image redaction is permanent)",
  btnStartRestore: "Start Restore",
  errPickMapAndTarget: "Please select both cloak_map.json and a target folder.",
  restoreDoneSummary:
    "Restore complete: {paths} paths restored, {files} reversible documents restored.",
  openDirBtn: "Open Folder",

  settingsTitle: "Settings",
  settingsSubtitle: "Customize language, light/dark theme, output defaults, and engine thresholds (saved locally).",
  appearanceSection: "Language & Appearance",
  languageLabel: "Display Language",
  languageDesc: "Follows your OS language by default; applies immediately.",
  languageAutoLabel: "Follow System",
  themeLabel: "Color Theme",
  themeDesc: "Follow OS theme, auto-switch by time of day, or set manually.",
  themeSystem: "System",
  themeAuto: "Auto (Day/Night)",
  themeLight: "Light",
  themeDark: "Dark",
  themeAutoHint: "Auto mode: Light from 07:00–19:00, Dark from 19:00–07:00.",

  workflowSection: "Output & Workflow",
  outputSuffixLabel: "Default Output Folder Suffix",
  outputSuffixDesc: "Appended to the source folder name when output folder is left blank.",
  anonFilePrefixLabel: "Anonymous File Prefix",
  anonDirPrefixLabel: "Anonymous Folder Prefix",
  autoOpenOutputLabel: "Auto-open output folder on completion",
  autoOpenOutputDesc: "Automatically reveal the redacted folder in Finder / Explorer when done.",
  rememberRulesLabel: "Remember my redaction rules",
  rememberRulesDesc: "Persist your rules & switches locally across app restarts.",

  advancedSection: "Document & PDF Engine",
  scannedPdfThresholdLabel: "Suspected Scanned PDF Threshold (chars)",
  scannedPdfThresholdDesc: "Pages with fewer extractable characters trigger a manual-review warning.",
  pdfFallbackLabel: "PDF Fallback Mask Text",
  pdfFallbackDesc: "Fallback text drawn when replacement characters cannot be rendered.",

  aboutSection: "About Folder Cloak",
  aboutOfflineNote: "Version v{version} · 100% Offline · Zero Telemetry",
  resetDefaultsBtn: "Reset to Defaults",
  resetDoneToast: "Settings reset to defaults",
};

const ja: Messages = {
  ...en,
  appSubtitle: "完全オフライン文書・フォルダ一括マスキングツール",
  tabMask: "マスキング",
  tabRestore: "復元",
  tabSettings: "設定",
  step1Title: "対象を選択",
  readonlyBadge: "コピー後に処理・原本は不変",
  dropHintTitle: "ファイルかフォルダをドロップ、またはクリックしてフォルダを選択",
  dropHintSub: "Office / WPS / PDF / Markdown / TXT・画像（オフラインOCR対応）",
  sourcePathLabel: "元のファイルまたはフォルダ",
  outputPathLabel: "出力フォルダ（省略時は自動作成）",
  outputAutoPlaceholder: "自動生成",
  browseBtn: "フォルダ",
  fileBtn: "ファイル",
  chooseBtn: "選択",
  step2Title: "手動ルールとオプション",
  importCsvJson: "CSV / JSON 読込",
  addRule: "ルール追加",
  colFind: "機密ワード（検索）",
  colReplace: "置換後（仮名）",
  colAction: "操作",
  optRenameFiles: "ファイル名を変更",
  optRenameDirs: "サブフォルダ名を変更",
  optReplaceContent: "文書内の文字を置換",
  optClearMetadata: "作成者メタデータを消去",
  optCaseSensitive: "大文字・小文字を区別",
  optAnonymousMode: "連番匿名モード (File_001)",
  btnDryRun: "スキャンして確認",
  btnApply: "マスキングしたコピーを作成",
  step3Title: "ファイルと対象範囲",
  restoreTitle: "マップからワンクリック復元",
  btnStartRestore: "復元を開始",
  tableCellsMaskedStat: " · テーブル列マスク {count} セル",
  outputShareReadyLabel: "匿名化出力フォルダ（共有前に確認推奨）：",
  outputNeedsReviewLabel: "出力フォルダ（共有前に下の警告を確認してください）：",
  mapOutsideNote: "（出力フォルダ外に保存済み・ローカル保管専用）",
  preShareReviewTitle: "共有前に確認（{count} 件）",
  openOutputDir: "出力フォルダを開く",
  openDirBtn: "フォルダを開く",
  settingsTitle: "設定",
  settingsSubtitle: "言語・テーマ・出力ルール・エンジン設定をカスタマイズできます",
  appearanceSection: "言語と外観",
  languageLabel: "表示言語",
  languageDesc: "初期設定はOSの言語に自動一致します",
  languageAutoLabel: "システムに従う",
  themeLabel: "外観テーマ",
  themeDesc: "システム連動・時間帯自動切替・手動選択に対応",
  themeSystem: "システムに従う",
  themeAuto: "自動（昼ライト/夜ダーク）",
  themeLight: "ライト",
  themeDark: "ダーク",
  themeAutoHint: "自動モード：07:00–19:00 ライト、19:00–07:00 ダーク",
  workflowSection: "出力とワークフロー",
  outputSuffixLabel: "既定の出力フォルダ接尾辞",
  anonFilePrefixLabel: "匿名ファイル接頭辞",
  anonDirPrefixLabel: "匿名フォルダ接頭辞",
  autoOpenOutputLabel: "完了後に出力フォルダを自動で開く",
  rememberRulesLabel: "前回の置換ルールを記憶する",
  advancedSection: "文書・PDF エンジン設定",
  scannedPdfThresholdLabel: "スキャンPDF判定しきい値（文字数）",
  pdfFallbackLabel: "PDF 代替マスク文字",
  aboutSection: "Folder Cloak について",
  aboutOfflineNote: "バージョン v{version} · 完全オフライン動作",
  resetDefaultsBtn: "初期設定に戻す",
  resetDoneToast: "初期設定に戻しました",
};

const ko: Messages = {
  ...en,
  appSubtitle: "100% 오프라인 문서·폴더 일괄 마스킹 도구",
  tabMask: "마스킹",
  tabRestore: "복원",
  tabSettings: "설정",
  step1Title: "처리할 대상 선택",
  readonlyBadge: "복사 후 처리 · 원본 절대 유지",
  dropHintTitle: "파일 또는 폴더를 끌어놓거나 클릭하여 폴더 선택",
  dropHintSub: "Office / WPS / PDF / Markdown / TXT 및 이미지(오프라인 OCR) 지원",
  sourcePathLabel: "파일 또는 폴더",
  outputPathLabel: "출력 폴더 (선택, 비우면 자동 생성)",
  outputAutoPlaceholder: "자동 생성",
  browseBtn: "폴더",
  fileBtn: "파일",
  chooseBtn: "선택",
  step2Title: "수동 치환 및 옵션",
  importCsvJson: "CSV / JSON 가져오기",
  addRule: "규칙 추가",
  colFind: "민감 단어 (찾기)",
  colReplace: "대체 단어 (가명)",
  colAction: "작업",
  optRenameFiles: "파일명 변경",
  optRenameDirs: "하위 폴더명 변경",
  optReplaceContent: "문서 본문 치환",
  optClearMetadata: "작성자 메타데이터 삭제",
  optCaseSensitive: "대소문자 구분",
  optAnonymousMode: "익명 번호 모드 (File_001)",
  btnDryRun: "스캔 및 확인",
  btnApply: "마스킹 사본 만들기",
  step3Title: "파일 및 처리 범위",
  restoreTitle: "매핑 파일로 원클릭 복원",
  btnStartRestore: "복원 시작",
  tableCellsMaskedStat: " · 표 열 마스킹 {count}셀",
  outputShareReadyLabel: "비식별 출력 폴더(공유 전 확인 권장): ",
  outputNeedsReviewLabel: "출력 폴더(공유 전 아래 경고를 확인하세요): ",
  mapOutsideNote: " (출력 폴더 외부에 저장됨 · 로컬 보관 전용)",
  preShareReviewTitle: "공유 전 확인할 항목 {count}건",
  openOutputDir: "출력 폴더 열기",
  openDirBtn: "폴더 열기",
  settingsTitle: "설정",
  settingsSubtitle: "언어, 라이트/다크 테마, 기본 출력 및 엔진 옵션을 설정합니다",
  appearanceSection: "언어 및 화면 테마",
  languageLabel: "표시 언어",
  languageDesc: "기본값은 시스템 언어를 자동으로 따릅니다",
  languageAutoLabel: "시스템 언어 따르기",
  themeLabel: "테마 모드",
  themeDesc: "시스템 연동, 시간대 자동 전환 또는 수동 선택",
  themeSystem: "시스템 설정",
  themeAuto: "자동 (주간/야간)",
  themeLight: "라이트",
  themeDark: "다크",
  themeAutoHint: "자동 모드: 07:00–19:00 라이트, 19:00–07:00 다크",
  workflowSection: "출력 및 작업 흐름",
  outputSuffixLabel: "기본 출력 폴더 접미사",
  anonFilePrefixLabel: "익명 파일 접두사",
  anonDirPrefixLabel: "익명 폴더 접두사",
  autoOpenOutputLabel: "완료 시 출력 폴더 자동 열기",
  rememberRulesLabel: "마지막 치환 규칙 기억하기",
  advancedSection: "문서 및 PDF 엔진",
  scannedPdfThresholdLabel: "스캔 PDF 감지 기준 (글자 수)",
  pdfFallbackLabel: "PDF 대체 마스크 문자",
  aboutSection: "Folder Cloak 정보",
  aboutOfflineNote: "버전 v{version} · 100% 오프라인 로컬 실행",
  resetDefaultsBtn: "기본값으로 초기화",
  resetDoneToast: "기본 설정으로 초기화되었습니다",
};

const es: Messages = {
  ...en,
  appSubtitle: "Anonimización offline de carpetas y documentos · 100% local",
  tabMask: "Anonimizar",
  tabRestore: "Restaurar",
  tabSettings: "Ajustes",
  step1Title: "Elegir documentos",
  readonlyBadge: "Copia segura · Originales intactos",
  dropHintTitle: "Arrastra un archivo o carpeta, o haz clic para elegir una carpeta",
  dropHintSub: "Compatible con Office / WPS / PDF / Markdown / TXT e imágenes (OCR offline)",
  sourcePathLabel: "Archivo o carpeta",
  outputPathLabel: "Carpeta de salida (opcional)",
  outputAutoPlaceholder: "Automática",
  browseBtn: "Carpeta",
  fileBtn: "Archivo",
  chooseBtn: "Elegir",
  step2Title: "Reglas y opciones",
  importCsvJson: "Importar CSV / JSON",
  addRule: "Añadir regla",
  colFind: "Término sensible",
  colReplace: "Reemplazo",
  colAction: "Acción",
  optRenameFiles: "Renombrar archivos",
  optRenameDirs: "Renombrar subcarpetas",
  optReplaceContent: "Reemplazar texto interno",
  optClearMetadata: "Limpiar metadatos",
  optCaseSensitive: "Distinguir mayúsculas",
  optAnonymousMode: "Modo anónimo (File_001)",
  btnDryRun: "Escanear y revisar",
  btnApply: "Crear copia anonimizada",
  step3Title: "Archivos y alcance",
  restoreTitle: "Restaurar en un clic",
  btnStartRestore: "Iniciar restauración",
  tableCellsMaskedStat: " · Celdas enmascaradas {count}",
  outputShareReadyLabel: "Carpeta de salida redactada (revise antes de compartir): ",
  outputNeedsReviewLabel: "Carpeta de salida (revise las advertencias antes de compartir): ",
  mapOutsideNote: " (guardado fuera de la carpeta — conservar en local)",
  preShareReviewTitle: "Revisar antes de compartir ({count})",
  openOutputDir: "Abrir carpeta de salida",
  openDirBtn: "Abrir carpeta",
  settingsTitle: "Ajustes",
  settingsSubtitle: "Personaliza idioma, tema claro/oscuro y opciones del motor",
  appearanceSection: "Idioma y apariencia",
  languageLabel: "Idioma de interfaz",
  languageDesc: "Usa el idioma del sistema por defecto",
  languageAutoLabel: "Seguir al sistema",
  themeLabel: "Tema de color",
  themeDesc: "Seguir al sistema, automático día/noche o manual",
  themeSystem: "Sistema",
  themeAuto: "Automático (Día/Noche)",
  themeLight: "Claro",
  themeDark: "Oscuro",
  themeAutoHint: "Automático: Claro 07:00–19:00, Oscuro 19:00–07:00",
  workflowSection: "Salida y flujo de trabajo",
  outputSuffixLabel: "Sufijo de carpeta de salida",
  anonFilePrefixLabel: "Prefijo de archivo anónimo",
  anonDirPrefixLabel: "Prefijo de carpeta anónima",
  autoOpenOutputLabel: "Abrir carpeta al finalizar",
  rememberRulesLabel: "Recordar mis reglas de reemplazo",
  advancedSection: "Motor de documentos y PDF",
  scannedPdfThresholdLabel: "Umbral de PDF escaneado (caracteres)",
  pdfFallbackLabel: "Texto de máscara PDF alternativo",
  aboutSection: "Acerca de Folder Cloak",
  aboutOfflineNote: "Versión v{version} · 100% Offline",
  resetDefaultsBtn: "Restablecer valores",
  resetDoneToast: "Ajustes restablecidos",
};

const fr: Messages = {
  ...en,
  appSubtitle: "Anonymisation hors ligne de dossiers et documents · 100% local",
  tabMask: "Anonymiser",
  tabRestore: "Restaurer",
  tabSettings: "Paramètres",
  step1Title: "Choisir les documents",
  readonlyBadge: "Copie sécurisée · Originaux intacts",
  dropHintTitle: "Glissez un fichier ou dossier, ou cliquez pour choisir un dossier",
  dropHintSub: "Compatible Office / WPS / PDF / Markdown / TXT & images (OCR hors ligne)",
  sourcePathLabel: "Fichier ou dossier",
  outputPathLabel: "Dossier de sortie (optionnel)",
  outputAutoPlaceholder: "Automatique",
  browseBtn: "Dossier",
  fileBtn: "Fichier",
  chooseBtn: "Choisir",
  step2Title: "Règles et options",
  importCsvJson: "Importer CSV / JSON",
  addRule: "Ajouter une règle",
  colFind: "Terme sensible",
  colReplace: "Remplacement",
  colAction: "Action",
  optRenameFiles: "Renommer les fichiers",
  optRenameDirs: "Renommer les sous-dossiers",
  optReplaceContent: "Remplacer le texte interne",
  optClearMetadata: "Effacer les métadonnées",
  optCaseSensitive: "Sensible à la casse",
  optAnonymousMode: "Mode anonyme (File_001)",
  btnDryRun: "Analyser et vérifier",
  btnApply: "Créer une copie anonymisée",
  step3Title: "Fichiers et périmètre",
  restoreTitle: "Restauration en un clic",
  btnStartRestore: "Lancer la restauration",
  tableCellsMaskedStat: " · Cellules masquées {count}",
  outputShareReadyLabel: "Dossier de sortie anonymisé (vérifiez avant partage) : ",
  outputNeedsReviewLabel: "Dossier de sortie (vérifiez les alertes ci-dessous avant partage) : ",
  mapOutsideNote: " (enregistré hors du dossier — à conserver en local)",
  preShareReviewTitle: "À vérifier avant partage ({count})",
  openOutputDir: "Ouvrir le dossier de sortie",
  openDirBtn: "Ouvrir le dossier",
  settingsTitle: "Paramètres",
  settingsSubtitle: "Langue, thème clair/sombre, sortie par défaut et moteur",
  appearanceSection: "Langue et apparence",
  languageLabel: "Langue d'affichage",
  languageDesc: "Suit automatiquement la langue du système par défaut",
  languageAutoLabel: "Langue du système",
  themeLabel: "Thème de couleur",
  themeDesc: "Système, automatique jour/nuit ou manuel",
  themeSystem: "Système",
  themeAuto: "Automatique (Jour/Nuit)",
  themeLight: "Clair",
  themeDark: "Sombre",
  themeAutoHint: "Auto : Clair de 07h à 19h, Sombre de 19h à 07h",
  workflowSection: "Sortie et flux de travail",
  outputSuffixLabel: "Suffixe du dossier de sortie",
  anonFilePrefixLabel: "Préfixe de fichier anonyme",
  anonDirPrefixLabel: "Préfixe de dossier anonyme",
  autoOpenOutputLabel: "Ouvrir le dossier à la fin",
  rememberRulesLabel: "Mémoriser mes règles de remplacement",
  advancedSection: "Moteur documents & PDF",
  scannedPdfThresholdLabel: "Seuil PDF scanné (caractères)",
  pdfFallbackLabel: "Texte de masque PDF de secours",
  aboutSection: "À propos de Folder Cloak",
  aboutOfflineNote: "Version v{version} · 100% hors ligne",
  resetDefaultsBtn: "Réinitialiser",
  resetDoneToast: "Paramètres réinitialisés",
};

export const TRANSLATIONS: Record<SupportedLocale, Messages> = {
  "zh-CN": zhCN,
  en,
  ja,
  ko,
  es,
  fr,
};

export function detectSystemLocale(): SupportedLocale {
  const navLang = (
    typeof navigator !== "undefined"
      ? navigator.languages?.[0] || navigator.language || "en"
      : "en"
  ).toLowerCase();

  if (navLang.startsWith("zh")) return "zh-CN";
  if (navLang.startsWith("ja")) return "ja";
  if (navLang.startsWith("ko")) return "ko";
  if (navLang.startsWith("es")) return "es";
  if (navLang.startsWith("fr")) return "fr";
  return "en";
}

export function resolveLocale(pref: LanguagePreference): SupportedLocale {
  return pref === "auto" ? detectSystemLocale() : pref;
}

export function formatMsg(
  template: string,
  vars: Record<string, string | number>,
): string {
  return template.replace(/\{(\w+)\}/g, (_, k) =>
    k in vars ? String(vars[k]) : `{${k}}`,
  );
}
