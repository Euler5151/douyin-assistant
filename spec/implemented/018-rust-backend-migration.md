# Spec 018：Rust 后端迁移总纲

## 背景

`douyin_assistant` 当前后端为 FastAPI + Playwright + SQLite，spec 014-017 已建立 385 条特征测试并完成后端模块化重构。本次要求把后端整体切换为 Rust，并继续以特征测试锁定行为，同时把关键核心功能规格化。

## 目标

1. 后端运行时切换为 Rust：HTTP、WebSocket、SSE、采集、转写、查询、洞察、行动、报告、CLI 与评测均由 Rust 实现。
2. 对外契约不变：HTTP 路径、请求/响应字段、状态码、WebSocket 消息结构、SSE 事件序列、数据文件格式、前端静态页面行为保持一致。
3. 先锁定再重写：以 Python 现状为基线，用语言无关的契约测试与黄金夹具锁定行为，Rust 实现必须通过同一套断言。
4. 关键核心功能各自成规格：数据层、分析层、服务层、AI 与转写、采集器、切换清理分别记录范围与验收标准。

## 契约不变量

- 数据目录与文件名不变：`data/comments.jsonl`、`data/transcripts.jsonl`、`data/search.db`、`data/actions.db`、`data/reports/`、`data/diagnostics/`、`browser_data/`。
- SQLite 表结构、列名与查询排序保持兼容，Python 写出的索引与行动库可被 Rust 直接读取。
- 前端 `app/static/index.html` 不修改；所有 `/api/*` 与 `/ws/comments` 调用保持可用。
- AI 问答仍使用 DeepSeek OpenAI 兼容接口，语音识别仍使用 DashScope `qwen3-asr-flash`；本次不更换模型提供商。
- 密钥只来自 `.env` 或环境变量，不写入代码、日志与报告。

## 迁移阶段

| 规格 | 范围 |
| --- | --- |
| 019 | 行为清单、契约测试与黄金夹具基线 |
| 020 | 配置、模型、JSONL、评论存储、本地查询索引、CLI 查询与评测 |
| 021 | 规则洞察、行动队列、报告与导出 |
| 022 | Axum 服务装配、HTTP/WebSocket、静态前端与监控接口 |
| 023 | 证据检索、DeepSeek SSE 问答、主播语音转写与 ASR |
| 024 | 基于 CDP 的浏览器采集器与音频捕获 |
| 025 | 并行切换与最终验收（保留 Python 原文件，不覆盖不删除） |

## 非目标

- 不新增业务功能，不调整提示词、规则关键词、选择器、文案与配置默认值。
- 不修改前端视觉与交互，不引入前端框架或构建步骤。
- 不做性能优化或架构升级，除非为达成 Rust 等价实现所必需。
- 不在本规格内修复既有行为缺陷；发现缺陷另开规格。

## 验收标准

- 契约测试在 Python 基线上先全部通过，再在 Rust 后端上全部通过；Rust 黄金夹具与 Python 输出一致。
- `cargo test`、`cargo build --release` 通过；Rust 代码无编译警告。
- Rust 后端可独立运行；Python 应用、启动脚本、既有测试与文档保留原样，不被覆盖或删除。
- `python scripts/spec_sync.py --check` 通过。
- 真实浏览器采集与真实模型调用无法在自动化环境验证的内容，在对应规格中明确标注“未验证”。

## 风险与应对

- CDP 与 Playwright 的页面回调机制不同：采集器改用 CDP `Runtime.addBinding` 事件接收页面回调，外部批量语义与去重规则保持不变，并在规格 024 记录差异。
- 真实直播间 DOM 与登录态不可自动化：选择器与页面脚本只做搬移，真实环境验证单独标注。
- Python 与 Rust 的浮点、时间、JSON 序列化细节可能不同：以黄金夹具锁定 insights、报告、评测与 SSE 字段。
