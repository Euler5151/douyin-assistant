# Spec 019：Rust 迁移的契约测试与黄金夹具

## 背景

现有 385 条 pytest 直接导入 Python 模块，无法用于验证 Rust 实现。迁移前需要一套语言无关的行为契约，先锁定 Python 现状，再让 Rust 通过同一套断言。

## 目标

1. 盘点后端对外可观察行为，形成行为清单。
2. 新增黑盒契约测试：通过真实进程启动后端，只使用 HTTP、WebSocket 与 SSE 验证行为。
3. 新增黄金夹具：用 Python 现状生成纯函数输出（洞察、报告、评测等），供 Rust 单元测试逐字比对。
4. 同一套契约测试与黄金夹具先对 Python 全绿，再对 Rust 全绿。

## 行为清单

### HTTP

| 接口 | 锁定要点 |
| --- | --- |
| `GET /api/status` | 字段集合与顺序、初始值、错误状态 |
| `GET /api/health` | 浏览器未打开时的完整字段骨架与 `last_error` |
| `POST /api/start` | URL 校验文案、空值 422、重复启动拒绝、失败错误写入状态 |
| `POST /api/stop` | 幂等、停止后评论保留 |
| `POST /api/login` | 采集中拒绝文案；失败写入 `last_error` |
| `POST /api/diagnostics` | 浏览器未打开时的错误文案 |
| `GET /api/comments` | 总量、最近 N 条、limit 上下限截断 |
| `GET /api/query/comments` | 关键词、昵称、时间、意图、房间号、分页、非法时间 400 |
| `GET /api/query/insights` | 查询后洞察、`truncated` 语义 |
| `GET /api/insights` | 窗口、洞察结构、行动状态附加、计数 |
| `POST/GET/DELETE /api/actions` | 精选校验、幂等更新、筛选、删除返回值 |
| `POST /api/report` | 格式校验、返回路径与下载地址 |
| `POST /api/export` | 评论/行动 CSV、BOM、公式前缀防护 |
| `GET /api/download/{name}` | 文件类型、目录穿越拒绝、404 |
| `GET /api/transcript` | 状态字段、片段、limit 截断 |
| `POST /api/transcript/start` | 未监听与未配置密钥的错误文案 |
| `POST /api/transcript/stop` | 幂等状态 |
| `POST /api/ask` | SSE 事件序列、证据来源、截断标记、历史透传、证据不足短路 |

### WebSocket

- 连接后立即收到 `{type:"status", data:{...}}`。
- 客户端文本心跳不导致断连。
- 采集回调批次以单条 `{type:"comments", data:[...]}` 推送（由 Rust 集成测试用假采集器覆盖）。

### CLI 与评测

- `query`、`insights`、`eval` 的参数、JSON/文本输出、退出码与错误输出。
- 黄金集评测的 precision/recall/F1/命中率与未命中列表。

## 契约测试设计

- 测试位于 `tests/contract/`，用 `requests`、`websockets` 与标准库解析 SSE。
- 每个测试模块在临时工作目录启动后端进程：复制 `app/static`、写入种子 `comments.jsonl` 与 `transcripts.jsonl`。
- 后端通过环境变量选择：`CONTRACT_BACKEND=python|rust`；Python 启动 `run.py`，Rust 启动编译后的二进制。
- 推理服务用本地 Mock OpenAI 兼容服务器替代：`DEEPSEEK_BASE_URL` 指向 Mock，记录请求体并返回固定 SSE 分片。
- 禁用真实浏览器与真实模型：`/api/start` 只测试校验与失败分支，不触发 Edge；ASR 成功路径由 Rust 单元测试与 Mock 覆盖。
- 断言只依赖 HTTP/WS/SSE 可观察结果，不导入 `app` 包。

## 黄金夹具

位于 `server/tests/golden/`（Rust 测试读取），由 Python 现状生成：

- `insights.json`：固定评论集与固定 `now` 的洞察输出。
- `evidence.json`：固定问题集的来源 id 与充分性。
- `report.md`、`report.html`、`comments.csv`、`actions.csv`：固定评论/行动/时间的渲染结果。
- `evaluation.json`：黄金集评测指标与未命中列表。

## 非目标

- 不用黑盒契约覆盖所有 Python 内部错误分支；这些由 Rust 单元测试补齐。
- 不要求真实直播间、真实 DeepSeek、真实 DashScope 在自动化中通过。

## 验收标准

- 契约测试在 Python 后端上全部通过，并通过同一套断言约束 Rust。
- 黄金夹具由 Python 现状生成且内容稳定可复现。
- 契约测试不读取或修改真实 `data/`、`browser_data/`。
- 迁移完成后契约测试默认指向 Rust 后端并全部通过。

## 未验证项

- 真实浏览器采集、登录态、真实模型响应与前端视觉效果不在本规格验证范围。
