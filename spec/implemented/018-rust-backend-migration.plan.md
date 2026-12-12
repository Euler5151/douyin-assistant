# 计划 018：Rust 后端迁移总纲

## 任务

- [x] 建立 Python 基线：运行 `python -m pytest -q`，记录 385 条既有测试通过证据。
- [x] 完成 019 契约测试与黄金夹具，并在 Python 后端上全部通过。
- [x] 完成 020 数据层 Rust 实现与对应测试。
- [x] 完成 021 分析层 Rust 实现与对应测试。
- [x] 完成 022 服务层 Rust 实现与对应测试。
- [x] 完成 023 AI 问答与语音转写 Rust 实现与对应测试。
- [x] 完成 024 采集器 Rust 实现与对应测试。
- [x] 完成 025 并行切换与最终验收，保留 Python 原文件。
- [x] 最终验收：`cargo test`、`cargo build --release`、契约测试、`python scripts/spec_sync.py --check` 全部通过。

## 验证证据

- Python 基线：385 条既有测试通过；加入契约测试后 `python -m pytest -q` 为 446 passed。
- 契约测试：Python 后端 61 passed；Rust 后端 61 passed（debug 与 release 二进制均验证）。
- Rust 测试：29 passed（3 采集器单元 + 5 CLI + 9 数据层 + 6 黄金夹具 + 4 服务流程 + 2 转写流程）。
- 构建：`cargo build --release` 成功；`cargo check --all-targets` 无警告。
- 数据互通：Python 写出的 `search.db` 由 Rust 读取通过；Rust 写出的 `search.db` 由 Python 读取通过。
- 真实直播间采集：未验证，需要用户环境与登录态，见规格 024。
- 运行环境：Rust 1.100.1，crates.io 镜像 rsproxy；Edge 位于 `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`。
