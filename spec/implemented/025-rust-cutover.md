# Spec 025：并行切换与最终验收

## 背景

Rust 实现通过契约测试后，需要提供一个可独立运行的新后端入口。用户明确要求：不得覆盖、删除或改写原有文件。因此 Python 后端、启动脚本、既有测试与文档全部保持原样，Rust 以新增目录并行存在，由运行命令选择使用哪套后端。

## 目标

1. 新增 `server/` Rust 后端，可独立启动并服务现有前端静态页面。
2. 保留 `app/` Python 后端、`run.py`、既有 pytest 测试、`AGENTS.md`、`README.md` 与依赖文件，不做覆盖或删除。
3. 保留契约测试与规格同步工具，契约测试可分别指向 Python 或 Rust。
4. 只用新增文件记录 Rust 运行方式，不修改原文件内容。

## 功能契约

- Rust 启动：`cargo run --manifest-path server/Cargo.toml --release -- serve --port 8766`，默认自动打开浏览器；`--no-open` 关闭。
- Rust 查询：`cargo run --manifest-path server/Cargo.toml --release -- query --q 价格 --json`。
- Rust 洞察：`cargo run --manifest-path server/Cargo.toml --release -- insights --q 价格 --json`。
- Rust 评测：`cargo run --manifest-path server/Cargo.toml --release -- eval`。
- 契约测试：`python -m pytest tests/contract -q` 默认指向 Rust 二进制；`CONTRACT_BACKEND=python` 可回归 Python 基线。
- 规格同步：`python scripts/spec_sync.py --check` 保持可用。

## 文件边界

- 允许新增：`server/` 下全部 Rust 源码、测试、黄金夹具与 `server/.gitignore`；`tests/contract/`；`spec/` 下新增规格与计划；`spec/README.md` 按项目强制流程由同步工具重新生成。
- 禁止修改或删除：`app/`、`run.py`、`requirements.txt`、`requirements-dev.txt`、`pytest.ini`、`AGENTS.md`、`README.md`、`tests/` 下既有测试与工具、历史规格。
- `server/target/`、`__pycache__/`、`.pytest_cache/` 不提交；由新增的 `server/.gitignore` 忽略构建产物。
- 前端仍为 `app/static/index.html`，Rust 只读取，不修改。

## 非目标

- 不替换 Python 运行入口，不删除 Python 代码，不改写既有文档。
- 不修改前端页面、接口路径与数据格式。
- 不删除历史规格与课程材料。

## 验收标准

- `git status` 显示原有文件没有内容修改；新增内容集中在 `server/`、`tests/contract/` 与新增规格。
- Rust 后端可独立启动、加载历史数据并服务前端。
- `cargo test`、`cargo build --release`、`python -m pytest tests/contract -q`、`python scripts/spec_sync.py --check` 全部通过。
- Python 后端在 `CONTRACT_BACKEND=python` 下仍通过同一套契约测试。

## 未验证项

- 真实直播间、真实模型、真实语音识别的端到端效果未在自动化中验证，按既有规格标注。
