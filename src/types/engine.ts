export type PrivacyEntityType =
  | "id_number"
  | "phone"
  | "bank_card"
  | "email"
  | "person"
  | "org"
  | "address"
  | "other";

export type TableColumnStrategy =
  | "partial_mask"
  | "consistent_code"
  | "clear_column"
  | "skip";

export interface ReplacementRule {
  id: string;
  find: string;
  replace: string;
  case_sensitive?: boolean;
}

export interface TaskOptions {
  rename_files: boolean;
  rename_dirs: boolean;
  replace_content: boolean;
  clear_metadata: boolean;
  case_sensitive: boolean;
  anonymous_mode: boolean;
  anonymous_file_prefix?: string;
  anonymous_dir_prefix?: string;
  scanned_pdf_min_chars?: number;
  pdf_redact_fallback?: string;
  auto_detect?: boolean;
  auto_detect_types?: PrivacyEntityType[];
  whitelist?: string[];
}

export interface TableColumnStrategyInput {
  path: string;
  sheet: string;
  col_index: number;
  entity_type: PrivacyEntityType;
  strategy: TableColumnStrategy;
  row_start?: number;
  row_end?: number | null;
}

export interface TaskConfigPayload {
  source_dir: string;
  source_revision?: string;
  output_dir?: string;
  output_suffix?: string;
  rules: Array<{
    find: string;
    replace: string;
    case_sensitive?: boolean;
  }>;
  options: TaskOptions;
  exclude_paths: string[];
  table_column_strategies?: TableColumnStrategyInput[];
}

export interface EngineWarning {
  code: string;
  message: string;
  path?: string;
  page?: number;
  sheet?: string;
  cell?: string;
  char_count?: number;
  matched_terms?: string[];
}

export interface ProgressEvent {
  type: "progress";
  stage: string;
  current: number;
  total: number;
  percent: number;
  path: string;
  message: string;
}

export interface WarningEvent extends EngineWarning {
  type: "warning";
}

export interface ResultEvent {
  type: "result";
  command: "scan" | "apply" | "restore";
  data: unknown;
}

export interface ErrorEvent {
  type: "error";
  code: string;
  message: string;
  detail?: string;
}

export type EngineEvent =
  | ProgressEvent
  | WarningEvent
  | ResultEvent
  | ErrorEvent;

export interface DirPreviewItem {
  path: string;
  original_name: string;
  proposed_name: string;
  hits: Record<string, number>;
  auto_entity_count?: number;
}

export interface FilePreviewItem {
  path: string;
  original_name: string;
  proposed_name: string;
  name_changed: boolean;
  name_hits: Record<string, number>;
  content_hits: Record<string, number>;
  content_hit_count: number;
  auto_entity_count?: number;
  column_count?: number;
  supported_document: boolean;
  warnings: EngineWarning[];
}

export interface TableColumnProfile {
  path: string;
  sheet: string;
  col_index: number;
  col_letter: string;
  header: string;
  entity_type: PrivacyEntityType;
  estimated_rows: number;
  detection_source: "header" | "sampling";
  schema_signature: string;
  row_start?: number;
  row_end?: number | null;
  default_strategy: TableColumnStrategy;
  samples: Array<{ original: string; masked: string }>;
}

export interface EntityLocation {
  path: string;
  page?: number | null;
  offset: number;
  match: string;
  before?: string;
  after?: string;
  sheet?: string;
  cell?: string;
  source:
    | "directory"
    | "root"
    | "name"
    | "text"
    | "pdf"
    | "ocr"
    | "field"
    | "annotation"
    | "link"
    | "bookmark"
    | "attachment"
    | "excel";
}

export interface DetectedEntityItem {
  entity_type: PrivacyEntityType;
  value: string;
  suggested_mask: string;
  country: string;
  count: number;
  file_count: number;
  review_only?: boolean;
  variants?: string[];
  locations: EntityLocation[];
  manual_index?: number;
  path_count: number;
}

export interface ScanResult {
  source_dir: string;
  source_revision: string;
  source_name: string;
  source_is_file: boolean;
  output_dir: string;
  summary: {
    total_dirs_scanned: number;
    total_files_scanned: number;
    dirs_to_rename: number;
    files_with_hits: number;
    total_warnings: number;
    hits_by_rule: Record<string, number>;
    table_columns_detected?: number;
    entities_detected?: number;
  };
  dirs: DirPreviewItem[];
  files: FilePreviewItem[];
  table_columns?: TableColumnProfile[];
  detected_entities?: DetectedEntityItem[];
  warnings: EngineWarning[];
}

export interface ApplyResult {
  source_dir: string;
  output_dir: string;
  map_path: string;
  stats: {
    files_processed: number;
    files_modified: number;
    metadata_cleared: number;
    items_renamed: number;
    table_cells_masked?: number;
    content_hits_by_rule: Record<string, number>;
    name_hits_by_rule: Record<string, number>;
    total_warnings: number;
  };
  warnings: EngineWarning[];
}

export interface RestoreResult {
  map_path: string;
  target_dir: string;
  stats: {
    paths_restored: number;
    total_rename_ops: number;
    content_restored_files: number;
    total_warnings: number;
  };
  warnings: EngineWarning[];
}

export interface PagePreview {
  image: string;
  width: number;
  height: number;
  page: number;
  pages: number;
  marks: Record<string, [number, number, number, number][]>;
}
