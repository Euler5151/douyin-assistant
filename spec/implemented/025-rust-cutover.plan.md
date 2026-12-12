# 计划 025：并行切换与最终验收

## 任务

- [x] 确认 Rust 二进制在临时工作区可启动、服务前端并加载历史数据。
- [x] 契约测试默认指向 Rust 并全部通过。
- [x] 确认 Python 后端在 `CONTRACT_BACKEND=python` 下仍通过同一套契约测试。
- [x] 新增 `server/.gitignore` 忽略构建产物。
- [x] 检查 `git status`，确认原有源代码与文档没有内容修改。
- [x] 全量验收：`cargo test`、`cargo build --release`、契约测试、规格同步。

## 验证证据

- Rust 契约测试：61 passed；release 二进制同样 61 passed。
- Python 契约测试：61 passed；`python -m pytest -q` 446 passed（385 既有 + 61 契约）。
- Rust 测试：29 passed；`cargo build --release` 成功。
- 原有文件：`git status` 中未出现 `app/`、`run.py`、`requirements*.txt`、`pytest.ini`、`AGENTS.md`、`README.md`、既有测试的内容修改；`spec/README.md` 由项目强制同步工具重新生成。
- 新增内容集中在 `server/`、`tests/contract/`、`scripts/generate_golden.py` 与新增规格。
- 真实直播间：未验证。
