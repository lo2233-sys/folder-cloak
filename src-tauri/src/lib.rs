use serde_json::Value;
use std::path::{Path, PathBuf};
use std::process::Stdio;
use tauri::{AppHandle, Emitter};
use tauri_plugin_shell::process::CommandEvent;
use tauri_plugin_shell::ShellExt;
use tokio::io::{AsyncBufReadExt, BufReader};
use tokio::process::Command as TokioCommand;
use uuid::Uuid;

const ENGINE_EVENT_NAME: &str = "engine:event";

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
        let _ = app.emit(ENGINE_EVENT_NAME, &val);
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

#[tauri::command]
async fn run_engine_scan(app: AppHandle, config: Value) -> Result<Value, String> {
    let temp_path = write_temp_task_file(&config)?;
    let args = vec![
        "scan".to_string(),
        "--config".to_string(),
        temp_path.to_string_lossy().to_string(),
    ];
    let res = execute_engine(app, args).await;
    let _ = std::fs::remove_file(&temp_path);
    res
}

#[tauri::command]
async fn run_engine_apply(app: AppHandle, config: Value) -> Result<Value, String> {
    let temp_path = write_temp_task_file(&config)?;
    let args = vec![
        "apply".to_string(),
        "--config".to_string(),
        temp_path.to_string_lossy().to_string(),
    ];
    let res = execute_engine(app, args).await;
    let _ = std::fs::remove_file(&temp_path);
    res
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
        .invoke_handler(tauri::generate_handler![
            run_engine_scan,
            run_engine_apply,
            run_engine_restore,
            open_path_in_file_manager
        ])
        .run(tauri::generate_context!())
        .expect("error while running Folder Cloak Tauri application");
}
