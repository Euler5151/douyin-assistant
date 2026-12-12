# 计划 027：前端资源独立（P2）

## 任务

- [x] 计算 `app/static/index.html` 的 SHA-256，移动到 `web/index.html` 后复核一致。
- [x] 更新 Python `app/main.py` 静态目录为 `BASE_DIR / "web"`。
- [x] 更新 Rust `server/src/server.rs` 静态目录为 `<base-dir>/web`。
- [x] 更新 `tests/contract/conftest.py`，启动后端前复制 `web/`。
- [x] 更新 `AGENTS.md` 与 `README.md` 的静态路径引用。
- [x] 61 条契约测试对 Python 与 Rust 双跑通过。
- [x] `cargo test`、`cargo build --release`、`python -m pytest -q`、`python scripts/spec_sync.py --check` 通过。
- [x] 把本规格移动到 `spec/implemented/` 并记录验证证据。

## 验证证据

- 文件移动：`app/static/index.html` 移动到 `web/index.html`，SHA-256 移动前后一致。
- 哈希值：`D266E7738E40823B8BA7A4D98D080C331FCA6A64B4C969FD600E9486CE642265`。
- Python 静态目录：`BASE_DIR / "web"`；Rust 静态目录：`<base-dir>/web`。
- 契约测试：Python 后端 61 passed；Rust 后端 61 passed。
- Rust 测试：29 passed；`cargo build --release` 成功。
- 全量 Python 回归：446 passed（385 既有 + 61 契约）。
- `python scripts/spec_sync.py --check` 通过。
- 前端 HTML 内容未修改，未做真实浏览器视觉回归。
