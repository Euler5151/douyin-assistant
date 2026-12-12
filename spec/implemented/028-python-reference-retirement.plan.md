# 计划 028：Python 参考实现归档退役（P3）

## 任务

- [x] 新建 `legacy/python-backend/`，归档 `app/`、`run.py`、`requirements.txt`、旧测试与 `scripts/generate_golden.py`。
- [x] 保留 `tests/tooling/test_spec_sync.py` 与 `scripts/spec_sync.py`。
- [x] 更新 `tests/contract/conftest.py` 为 Rust-only，移除 `CONTRACT_BACKEND` 与 Python 启动分支。
- [x] 更新 `requirements-dev.txt` 为活动测试依赖。
- [x] 更新 `README.md` 与 `AGENTS.md` 的运行、测试、目录说明。
- [x] 验证活动 `pytest`、`cargo test`、`cargo build --release`、`spec_sync --check`。
- [x] 搜索活动目录，确认没有 `app.` 导入与 `CONTRACT_BACKEND`。
- [x] 把本规格移动到 `spec/implemented/` 并记录验证证据。

## 验证证据

- 归档结构：`legacy/python-backend/` 包含 `app/`、`run.py`、`requirements.txt`、`requirements-dev.txt`、`scripts/generate_golden.py` 与旧测试目录。
- 活动测试：76 passed（61 条 Rust 契约 + 15 条规格同步工具）。
- Rust 测试：29 passed；`cargo build --release` 成功。
- 契约测试：不再依赖 `CONTRACT_BACKEND`，只启动 Rust 二进制。
- 活动文档：`README.md`、`AGENTS.md` 已改为 Rust 运行方式，未检出 `Playwright`、`FastAPI`、`uvicorn`、`python run.py`、`app.cli`、`CONTRACT_BACKEND` 等残留。
- 归档旧测试未运行，仅作参考。
- 真实直播间、真实 DeepSeek 与 DashScope 调用仍未验证。
