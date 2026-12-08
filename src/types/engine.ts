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
}

export interface TaskConfigPayload {
  source_dir: string;
  output_dir?: string;
  rules: Array<{
    find: string;
    replace: string;
    case_sensitive?: boolean;
  }>;
  options: TaskOptions;
  exclude_paths: string[];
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
}

export interface FilePreviewItem {
  path: string;
  original_name: string;
  proposed_name: string;
  name_changed: boolean;
  name_hits: Record<string, number>;
  content_hits: Record<string, number>;
  content_hit_count: number;
  supported_document: boolean;
  warnings: EngineWarning[];
}

export interface ScanResult {
  source_dir: string;
  output_dir: string;
  summary: {
    total_dirs_scanned: number;
    total_files_scanned: number;
    dirs_to_rename: number;
    files_with_hits: number;
    total_warnings: number;
    hits_by_rule: Record<string, number>;
  };
  dirs: DirPreviewItem[];
  files: FilePreviewItem[];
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
