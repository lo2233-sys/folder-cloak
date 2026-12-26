import { invoke } from "@tauri-apps/api/core";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";
import { open } from "@tauri-apps/plugin-dialog";
import type {
  ApplyResult,
  EngineEvent,
  PagePreview,
  EntityLocation,
  RestoreResult,
  ScanResult,
  TaskConfigPayload,
} from "../types/engine";

const ENGINE_EVENT_NAME = "engine:event";

export function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export async function subscribeEngineEvents(
  handler: (event: EngineEvent) => void,
): Promise<UnlistenFn> {
  if (!isTauriRuntime()) {
    return () => {};
  }
  return listen<EngineEvent>(ENGINE_EVENT_NAME, (evt) => {
    if (evt.payload) {
      handler(evt.payload);
    }
  });
}

export async function pickFolder(title = "选择文件夹"): Promise<string | null> {
  if (!isTauriRuntime()) {
    throw new Error(
      "当前为浏览器预览模式，请通过 `npm run tauri dev` 在桌面窗口中调用系统文件选择器。",
    );
  }
  const selected = await open({
    title,
    directory: true,
    multiple: false,
  });
  return typeof selected === "string" ? selected : null;
}

export async function pickSourceFile(title: string): Promise<string | null> {
  if (!isTauriRuntime()) throw new Error("请在桌面应用中选择文件。");
  const selected = await open({ title, directory: false, multiple: false });
  return typeof selected === "string" ? selected : null;
}

export async function pickMapFile(): Promise<string | null> {
  if (!isTauriRuntime()) {
    throw new Error(
      "当前为浏览器预览模式，请通过 `npm run tauri dev` 在桌面窗口中调用系统文件选择器。",
    );
  }
  const selected = await open({
    title: "选择 cloak_map.json 映射表",
    directory: false,
    multiple: false,
    filters: [{ name: "JSON 映射表", extensions: ["json"] }],
  });
  return typeof selected === "string" ? selected : null;
}

export async function runEngineScan(
  config: TaskConfigPayload,
): Promise<ScanResult> {
  if (!isTauriRuntime()) {
    throw new Error(
      "请在 Tauri 桌面环境中运行扫描任务（`npm run tauri dev`）。",
    );
  }
  return invoke<ScanResult>("run_engine_scan", { config });
}

export async function runEngineApply(
  config: TaskConfigPayload,
): Promise<ApplyResult> {
  if (!isTauriRuntime()) {
    throw new Error(
      "请在 Tauri 桌面环境中执行脱敏任务（`npm run tauri dev`）。",
    );
  }
  return invoke<ApplyResult>("run_engine_apply", { config });
}

export async function runEngineRestore(
  mapPath: string,
  targetDir: string,
  restoreContent = true,
): Promise<RestoreResult> {
  if (!isTauriRuntime()) {
    throw new Error(
      "请在 Tauri 桌面环境中执行还原任务（`npm run tauri dev`）。",
    );
  }
  return invoke<RestoreResult>("run_engine_restore", {
    mapPath,
    targetDir,
    restoreContent,
  });
}

export async function openInFileManager(path: string): Promise<void> {
  if (!isTauriRuntime()) return;
  await invoke("open_path_in_file_manager", { path });
}

export async function subscribeOpenSettings(
  handler: () => void,
): Promise<UnlistenFn> {
  if (!isTauriRuntime()) {
    return () => {};
  }
  return listen("app:open-settings", () => {
    handler();
  });
}

export async function syncNativeMenuLanguage(locale: string): Promise<void> {
  if (!isTauriRuntime()) return;
  try {
    await invoke("set_app_menu_language", { locale });
  } catch {
    // Ignore on platforms without menu bar support
  }
}

export function readPage(
  source: string,
  path: string,
  page: number,
  targets: (Pick<EntityLocation, "offset" | "match" | "source"> & {
    id: string;
  })[],
) {
  return invoke<PagePreview>("run_engine_preview", {
    config: { source_dir: source, path, page, targets },
  });
}
