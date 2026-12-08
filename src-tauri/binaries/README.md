# Python Sidecar 二进制目录

在发布打包（第 3 步 `tauri build`）前，将 PyInstaller 编译出的单文件可执行程序放入本目录，并按本机目标三元组（`rustc --print host-tuple`）命名：

- macOS (Apple Silicon): `doc-engine-aarch64-apple-darwin`
- macOS (Intel): `doc-engine-x86_64-apple-darwin`
- Windows (x64): `doc-engine-x86_64-pc-windows-msvc.exe`

本地 `npm run tauri dev` 调试时无需预先编译二进制，Rust 后端会自动直连 `../engine/.venv/bin/python -m engine.cli`。
