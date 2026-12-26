use serde_json::Value;
use std::path::{Path, PathBuf};
use std::process::Stdio;
use tauri::menu::{Menu, MenuItemBuilder, PredefinedMenuItem, SubmenuBuilder};
use tauri::{AppHandle, Emitter};
use tauri_plugin_shell::process::CommandEvent;
use tauri_plugin_shell::ShellExt;
use tokio::io::{AsyncBufReadExt, BufReader};
use tokio::process::Command as TokioCommand;
use uuid::Uuid;

const ENGINE_EVENT_NAME: &str = "engine:event";
const OPEN_SETTINGS_EVENT: &str = "app:open-settings";
const MENU_ID_SETTINGS: &str = "open-settings";

struct MenuLabels {
    settings: &'static str,
    hide: &'static str,
    hide_others: &'static str,
    show_all: &'static str,
    quit: &'static str,
    edit: &'static str,
    undo: &'static str,
    redo: &'static str,
    cut: &'static str,
    copy: &'static str,
    paste: &'static str,
    select_all: &'static str,
    window: &'static str,
    minimize: &'static str,
    close_window: &'static str,
}

fn labels_for_locale(locale: &str) -> MenuLabels {
    let lower = locale.to_lowercase();
    if lower.starts_with("zh") {
        MenuLabels {
            settings: "设置…",
            hide: "隐藏 Folder Cloak",
            hide_others: "隐藏其他",
            show_all: "全部显示",
            quit: "退出 Folder Cloak",
            edit: "编辑",
            undo: "撤销",
            redo: "重做",
            cut: "剪切",
            copy: "拷贝",
            paste: "粘贴",
            select_all: "全选",
            window: "窗口",
            minimize: "最小化",
            close_window: "关闭窗口",
        }
    } else if lower.starts_with("ja") {
        MenuLabels {
            settings: "設定…",
            hide: "Folder Cloak を隠す",
            hide_others: "ほかを隠す",
            show_all: "すべてを表示",
            quit: "Folder Cloak を終了",
            edit: "編集",
            undo: "取り消す",
            redo: "やり直す",
            cut: "カット",
            copy: "コピー",
            paste: "ペースト",
            select_all: "すべてを選択",
            window: "ウインドウ",
            minimize: "しまう",
            close_window: "ウインドウを閉じる",
        }
    } else if lower.starts_with("ko") {
        MenuLabels {
            settings: "설정…",
            hide: "Folder Cloak 가리기",
            hide_others: "기타 가리기",
            show_all: "모두 보기",
            quit: "Folder Cloak 종료",
            edit: "편집",
            undo: "실행 취소",
            redo: "실행 복귀",
            cut: "오려두기",
            copy: "복사하기",
            paste: "붙여넣기",
            select_all: "모두 선택",
            window: "윈도우",
            minimize: "최소화",
            close_window: "윈도우 닫기",
        }
    } else if lower.starts_with("es") {
        MenuLabels {
            settings: "Ajustes…",
            hide: "Ocultar Folder Cloak",
            hide_others: "Ocultar otros",
            show_all: "Mostrar todo",
            quit: "Salir de Folder Cloak",
            edit: "Edición",
            undo: "Deshacer",
            redo: "Rehacer",
            cut: "Cortar",
            copy: "Copiar",
            paste: "Pegar",
            select_all: "Seleccionar todo",
            window: "Ventana",
            minimize: "Minimizar",
            close_window: "Cerrar ventana",
        }
    } else if lower.starts_with("fr") {
        MenuLabels {
            settings: "Réglages…",
            hide: "Masquer Folder Cloak",
            hide_others: "Masquer les autres",
            show_all: "Tout afficher",
            quit: "Quitter Folder Cloak",
            edit: "Édition",
            undo: "Annuler",
            redo: "Rétablir",
            cut: "Couper",
            copy: "Copier",
            paste: "Coller",
            select_all: "Tout sélectionner",
            window: "Fenêtre",
            minimize: "Réduire",
            close_window: "Fermer la fenêtre",
        }
    } else {
        MenuLabels {
            settings: "Settings…",
            hide: "Hide Folder Cloak",
            hide_others: "Hide Others",
            show_all: "Show All",
            quit: "Quit Folder Cloak",
            edit: "Edit",
            undo: "Undo",
            redo: "Redo",
            cut: "Cut",
            copy: "Copy",
            paste: "Paste",
            select_all: "Select All",
            window: "Window",
            minimize: "Minimize",
            close_window: "Close Window",
        }
    }
}

fn build_localized_menu(app: &AppHandle, locale: &str) -> tauri::Result<Menu<tauri::Wry>> {
    let l = labels_for_locale(locale);

    let settings_item = MenuItemBuilder::with_id(MENU_ID_SETTINGS, l.settings)
        .accelerator("CmdOrCtrl+,")
        .build(app)?;

    let app_submenu = SubmenuBuilder::new(app, "Folder Cloak")
        .item(&settings_item)
        .separator()
        .item(&PredefinedMenuItem::hide(app, Some(l.hide))?)
        .item(&PredefinedMenuItem::hide_others(app, Some(l.hide_others))?)
        .item(&PredefinedMenuItem::show_all(app, Some(l.show_all))?)
        .separator()
        .item(&PredefinedMenuItem::quit(app, Some(l.quit))?)
        .build()?;

    let edit_submenu = SubmenuBuilder::new(app, l.edit)
        .item(&PredefinedMenuItem::undo(app, Some(l.undo))?)
        .item(&PredefinedMenuItem::redo(app, Some(l.redo))?)
        .separator()
        .item(&PredefinedMenuItem::cut(app, Some(l.cut))?)
        .item(&PredefinedMenuItem::copy(app, Some(l.copy))?)
        .item(&PredefinedMenuItem::paste(app, Some(l.paste))?)
        .item(&PredefinedMenuItem::select_all(app, Some(l.select_all))?)
        .build()?;

    let window_submenu = SubmenuBuilder::new(app, l.window)
        .item(&PredefinedMenuItem::minimize(app, Some(l.minimize))?)
        .item(&PredefinedMenuItem::close_window(app, Some(l.close_window))?)
        .build()?;

    Menu::with_items(app, &[&app_submenu, &edit_submenu, &window_submenu])
}

#[tauri::command]
fn set_app_menu_language(app: AppHandle, locale: String) -> Result<(), String> {
    let menu = build_localized_menu(&app, &locale).map_err(|e| e.to_string())?;
    app.set_menu(menu).map_err(|e| e.to_string())?;
    Ok(())
}

/// Resolve project root (parent of `src-tauri`) during `tauri dev`.
fn dev_project_root() -> Option<PathBuf> {
    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    manifest_dir.parent().map(Path::to_path_buf)
}

/// Find the Python executable for dev mode (direct source execution without PyInstaller rebuild).
fn resolve_dev_python() -> Option<(PathBuf, PathBuf)> {
    if std::env::var("FOLDER_CLOAK_USE_SIDECAR").ok().as_deref() == Some("1") {
        return None;
    }
    let root = dev_project_root()?;

    if let Ok(custom) = std::env::var("FOLDER_CLOAK_DEV_PYTHON") {
        let p = PathBuf::from(custom);
        if p.exists() {
            return Some((p, root));
        }
    }

    if !cfg!(debug_assertions) {
        return None;
    }

    let candidates = [
        root.join("engine/.venv/bin/python"),
        root.join("engine/.venv/bin/python3"),
        root.join("engine/.venv/Scripts/python.exe"),
    ];
    for candidate in candidates {
        if candidate.exists() {
            return Some((candidate, root));
        }
    }
    None
}

/// Write a temporary task.json file in the OS temp directory (UTF-8, safe for CJK paths).
fn write_temp_task_file(config: &Value) -> Result<PathBuf, String> {
    let filename = format!("folder-cloak-task-{}.json", Uuid::new_v4());
    let path = std::env::temp_dir().join(filename);
    let serialized = serde_json::to_string_pretty(config)
        .map_err(|e| format!("序列化任务配置失败: {e}"))?;
    std::fs::write(&path, serialized).map_err(|e| format!("写入临时任务配置失败: {e}"))?;
    Ok(path)
}

/// Process a single stdout JSON Line: emit to frontend and capture terminal result/error.
fn handle_stdout_line(
    app: &AppHandle,
    line: &str,
    result_slot: &mut Option<Value>,
    error_slot: &mut Option<String>,
) {
    let trimmed = line.trim();
    if trimmed.is_empty() {
        return;
    }
    if let Ok(val) = serde_json::from_str::<Value>(trimmed) {
        // Results are returned directly to the caller. Never broadcast page images or source text.
        if val.get("type").and_then(Value::as_str) != Some("result") {
            let _ = app.emit(ENGINE_EVENT_NAME, &val);
        }
        match val.get("type").and_then(Value::as_str) {
            Some("result") => {
                *result_slot = Some(val.get("data").cloned().unwrap_or(val));
            }
            Some("error") => {
                let msg = val
                    .get("message")
                    .and_then(Value::as_str)
                    .unwrap_or("Python 引擎执行出错")
                    .to_string();
                *error_slot = Some(msg);
            }
            _ => {}
        }
    }
}

/// Run the Python CLI engine via dev venv or production Tauri Sidecar and stream JSON Lines.
async fn execute_engine(app: AppHandle, cli_args: Vec<String>) -> Result<Value, String> {
    let mut final_result: Option<Value> = None;
    let mut final_error: Option<String> = None;
    let mut stderr_lines: Vec<String> = Vec::new();

    if let Some((python_bin, project_root)) = resolve_dev_python() {
        // Dev mode: directly invoke `engine/.venv/bin/python -m engine.cli ...`
        let mut cmd = TokioCommand::new(&python_bin);
        cmd.current_dir(&project_root)
            .arg("-m")
            .arg("engine.cli")
            .args(&cli_args)
            .env("PYTHONUTF8", "1")
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        let mut child = cmd
            .spawn()
            .map_err(|e| format!("启动开发模式 Python 引擎失败 ({}): {e}", python_bin.display()))?;

        let stdout = child
            .stdout
            .take()
            .ok_or_else(|| "无法读取 Python 引擎标准输出".to_string())?;
        let stderr = child
            .stderr
            .take()
            .ok_or_else(|| "无法读取 Python 引擎错误输出".to_string())?;

        let stderr_handle = tokio::spawn(async move {
            let mut lines = BufReader::new(stderr).lines();
            let mut collected = Vec::new();
            while let Ok(Some(line)) = lines.next_line().await {
                collected.push(line);
            }
            collected
        });

        let mut out_lines = BufReader::new(stdout).lines();
        while let Ok(Some(line)) = out_lines.next_line().await {
            handle_stdout_line(&app, &line, &mut final_result, &mut final_error);
        }

        let status = child
            .wait()
            .await
            .map_err(|e| format!("等待 Python 引擎退出失败: {e}"))?;
        if let Ok(collected) = stderr_handle.await {
            stderr_lines = collected;
        }

        if let Some(err) = final_error {
            return Err(err);
        }
        if !status.success() {
            let detail = stderr_lines.join("\n");
            return Err(format!("引擎异常退出 ({status}): {detail}"));
        }
    } else {
        // Production mode: spawn bundled PyInstaller sidecar `binaries/doc-engine`
        let sidecar_cmd = app
            .shell()
            .sidecar("doc-engine")
            .map_err(|e| format!("无法加载 Sidecar 二进制 doc-engine: {e}"))?
            .args(&cli_args);

        let (mut rx, _child) = sidecar_cmd
            .spawn()
            .map_err(|e| format!("启动 Sidecar 进程失败: {e}"))?;

        let mut exit_code: Option<i32> = None;
        while let Some(event) = rx.recv().await {
            match event {
                CommandEvent::Stdout(bytes) => {
                    let chunk = String::from_utf8_lossy(&bytes);
                    for line in chunk.lines() {
                        handle_stdout_line(&app, line, &mut final_result, &mut final_error);
                    }
                }
                CommandEvent::Stderr(bytes) => {
                    stderr_lines.push(String::from_utf8_lossy(&bytes).to_string());
                }
                CommandEvent::Error(err) => {
                    return Err(format!("Sidecar 通信错误: {err}"));
                }
                CommandEvent::Terminated(payload) => {
                    exit_code = payload.code;
                }
                _ => {}
            }
        }

        if let Some(err) = final_error {
            return Err(err);
        }
        if exit_code.unwrap_or(1) != 0 {
            let detail = stderr_lines.join("\n");
            return Err(format!(
                "Sidecar 异常退出 (code={:?}): {detail}",
                exit_code
            ));
        }
    }

    final_result.ok_or_else(|| "引擎执行结束但未返回 result 事件".to_string())
}

async fn run_file_task(app: AppHandle, command: &str, config: Value) -> Result<Value, String> {
    let temp_path = write_temp_task_file(&config)?;
    let args = vec![
        command.to_string(),
        "--config".to_string(),
        temp_path.to_string_lossy().to_string(),
    ];
    let res = execute_engine(app, args).await;
    let _ = std::fs::remove_file(temp_path);
    res
}

#[tauri::command]
async fn run_engine_scan(app: AppHandle, config: Value) -> Result<Value, String> {
    run_file_task(app, "scan", config).await
}

#[tauri::command]
async fn run_engine_preview(app: AppHandle, config: Value) -> Result<Value, String> {
    run_file_task(app, "preview", config).await
}

#[tauri::command]
async fn run_engine_apply(app: AppHandle, config: Value) -> Result<Value, String> {
    run_file_task(app, "apply", config).await
}

#[tauri::command]
async fn run_engine_restore(
    app: AppHandle,
    map_path: String,
    target_dir: String,
    restore_content: bool,
) -> Result<Value, String> {
    let mut args = vec![
        "restore".to_string(),
        "--map".to_string(),
        map_path,
        "--target".to_string(),
        target_dir,
    ];
    if !restore_content {
        args.push("--no-restore-content".to_string());
    }
    execute_engine(app, args).await
}

#[tauri::command]
fn open_path_in_file_manager(path: String) -> Result<(), String> {
    #[cfg(target_os = "macos")]
    let mut cmd = {
        let mut c = std::process::Command::new("open");
        c.arg(&path);
        c
    };

    #[cfg(target_os = "windows")]
    let mut cmd = {
        let mut c = std::process::Command::new("explorer");
        c.arg(&path);
        c
    };

    #[cfg(all(unix, not(target_os = "macos")))]
    let mut cmd = {
        let mut c = std::process::Command::new("xdg-open");
        c.arg(&path);
        c
    };

    cmd.spawn()
        .map_err(|e| format!("无法打开文件夹 ({path}): {e}"))?;
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_shell::init())
        .setup(|app| {
            let sys_lang = std::env::var("LANG").unwrap_or_else(|_| "zh_CN".to_string());
            if let Ok(menu) = build_localized_menu(app.handle(), &sys_lang) {
                let _ = app.set_menu(menu);
            }
            Ok(())
        })
        .on_menu_event(|app, event| {
            if event.id().as_ref() == MENU_ID_SETTINGS {
                let _ = app.emit(OPEN_SETTINGS_EVENT, ());
            }
        })
        .invoke_handler(tauri::generate_handler![
            run_engine_scan,
            run_engine_preview,
            run_engine_apply,
            run_engine_restore,
            open_path_in_file_manager,
            set_app_menu_language
        ])
        .run(tauri::generate_context!())
        .expect("error while running Folder Cloak Tauri application");
}
