# Spec 028：Python 参考实现归档退役（P3）

## 背景

Spec 018-027 已完成 Rust 后端迁移、项目结构拆分与前端资源独立。用户已明确要求执行 P3。为遵守既有“不删除原文件”的偏好，P3 采用归档退役：Python 参考实现移入 `legacy/python-backend/`，保留可查阅，但不再参与运行、测试与依赖安装。

## 目标

1. 活动运行链路只保留 Rust 后端与 `web/` 前端。
2. 归档 Python 后端、启动脚本、后端依赖与仅针对 Python 实现的测试。
3. 契约测试改为 Rust-only，不再依赖 `CONTRACT_BACKEND=python`。
4. 保留 `scripts/spec_sync.py` 与其测试，规格流程继续可用。
5. 更新 `README.md` 与 `AGENTS.md` 的运行、测试与目录说明。

## 归档结构

```text
legacy/python-backend/
├── app/                     # 原 FastAPI 后端
├── run.py                   # 原启动入口
├── requirements.txt         # 原后端依赖
├── requirements-dev.txt     # 原旧测试依赖
├── scripts/generate_golden.py
└── tests/
    ├── api/ ai/ collector/ core/ frontend/ reporting/
    ├── fixtures/
    ├── conftest.py
    ├── utils.py
    └── tooling/test_cli.py test_cli_output.py test_evaluation.py
```

归档内容默认不被 pytest 收集，不作为活动维护对象。

## 活动结构

```text
server/                 # Rust 后端
web/index.html          # 前端单页
tests/contract/         # Rust 黑盒契约测试（61 条）
tests/tooling/          # 规格同步工具测试
scripts/spec_sync.py    # 规格索引工具
spec/                   # 规格与计划
course_materials/       # 黄金集与课程材料
data/ browser_data/     # 运行时数据，不提交
```

## 功能契约

- 活动代码与测试不得导入 `app` 包。
- `tests/contract/conftest.py` 只启动 Rust 二进制，不再支持 Python 后端。
- 活动 Python 测试仅保留 `tests/tooling/test_spec_sync.py`。
- 契约测试仍为 61 条，覆盖 HTTP、WebSocket、SSE、静态页面、CLI 之外的既有行为。
- Rust 测试仍为 29 条。
- `requirements-dev.txt` 只保留活动测试需要的依赖；后端依赖归档到 `legacy/python-backend/`。
- 数据文件路径、API 契约、前端内容不变。

## 非目标

- 不删除 Python 参考实现与旧测试，只归档。
- 不删除历史规格、课程材料、数据文件与 `web/`。
- 不修改 Rust 业务逻辑、API、前端与数据格式。
- 不把 `scripts/spec_sync.py` 改写为 Rust。

## 验收标准

- `legacy/python-backend/` 包含归档后端、启动脚本、旧测试与黄金集生成脚本。
- 活动 `pytest` 为 61 条契约 + 15 条规格工具测试，全部通过。
- `cargo test` 29 条通过，`cargo build --release` 成功。
- `python scripts/spec_sync.py --check` 通过。
- 活动目录搜索不到 `app.` 导入或 `CONTRACT_BACKEND`。
- `README.md`、`AGENTS.md` 的运行与目录说明与 Rust-only 一致。

## 未验证项

- 归档的 Python 旧测试不再运行，仅作参考。
- 真实直播间、真实 DeepSeek 与 DashScope 调用沿用 Spec 023、024 的未验证状态。
