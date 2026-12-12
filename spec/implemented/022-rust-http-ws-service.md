# Spec 022：Rust HTTP/WebSocket 服务层

## 背景

服务层负责应用装配、共享状态、REST 接口、WebSocket 推送与静态前端。前端契约与错误文案必须与 FastAPI 版本一致，避免页面改动。

## 目标

1. 使用 Axum/Tokio 实现与 FastAPI 等价的服务装配、路由、静态文件与生命周期。
2. 实现监控、评论、查询、洞察、行动、报告、转写状态、WebSocket 全部非 AI 路由。
3. 提供采集器抽象，使服务层可在无浏览器环境下用测试替身验证启动、停止、广播与健康状态。

## 功能契约

### 应用装配

- 启动时加载配置、恢复 `comments.jsonl` 与 `transcripts.jsonl`、重建查询索引。
- 静态前端目录为 `<base-dir>/app/static`，挂在 API 路由之后。
- 退出时若采集器运行则停止。
- 启动参数：`serve --host`（默认 `127.0.0.1`）、`--port`（默认 `8765`）、`--no-open`；默认启动后延迟打开浏览器。

### 共享状态

- 当前监听地址、最近错误、当前房间号。
- 评论存储、查询索引、行动库、报告服务、转写存储与服务、AI 服务、采集器、连接管理器。
- 采集回调顺序：写评论存储、写查询索引（房间号为空时为 `""`）、WebSocket 广播 `{type:"comments", data:[...]}`。

### 路由契约

- `POST /api/start`：URL 必须包含 `live.douyin.com`，否则返回固定校验文案；运行中拒绝；失败写入 `last_error` 并返回 `启动失败：<原因>`；成功返回 `selector`、`comment_count`、`health`、`warning`，并广播 `{type:"status", data:{monitoring:true, url}}`。
- `POST /api/stop`：先停止转写，再停止采集；未运行时幂等返回；停止后清空当前地址与房间号并广播 `{monitoring:false}`。
- `GET /api/status`：`monitoring`、`live_url`、`comment_count`、`ai_ready`、`error`。
- `GET /api/health`：采集健康字段 + `last_error`。
- `POST /api/login`：运行中拒绝；失败返回 `打开登录窗口失败：<原因>` 并写入 `last_error`。
- `POST /api/diagnostics`：失败返回 `保存诊断快照失败：<原因>`。
- `GET /api/comments`：`limit` 默认 200，夹取 1..2000，返回最近 N 条与总数。
- `GET /api/query/comments`：筛选参数与 020 一致，`limit` 夹取 1..1000，`offset` 不小于 0。
- `GET /api/query/insights`：查询后生成全场洞察，返回 `total`、`truncated`、`window`、`insights`。
- `GET /api/insights`：返回 `window`、带行动状态的 `insights`、`counts`。
- `POST /api/actions`：评论不存在与洞察失效使用固定错误文案；成功返回最新行动记录。
- `GET /api/actions`、`DELETE /api/actions/{type}/{id}`：筛选、计数与删除返回值保持。
- `POST /api/report`、`POST /api/export`、`GET /api/download/{filename}`：与 021 一致。
- `GET /api/transcript`、`POST /api/transcript/start`、`POST /api/transcript/stop`：与 023 一致。
- `POST /api/ask`：与 023 一致。
- 未知路径返回 404。

### WebSocket

- `/ws/comments` 接受后立即发送当前状态，字段与 `GET /api/status` 相同。
- 客户端发送任意文本作为心跳，服务端保持连接。
- 广播 JSON 中文不转义；失效连接静默移除。
- 多客户端同时收到同一批次评论。

### 采集器抽象

- 服务层依赖 `CollectorControl` 接口：`running`、`start`、`stop`、`health`、`open_login`、`capture_diagnostics`、`start_audio_capture`、`stop_audio_capture`。
- 真实实现见 024；测试替身可注入启动失败、健康状态、诊断错误与音频错误。

## 非目标

- 不新增接口、不修改前端、不增加 CORS 或鉴权。
- 不改变错误文案、字段名与事件结构。

## 验收标准

- 契约测试 HTTP 与 WebSocket 用例在 Rust 后端通过。
- Rust 集成测试用假采集器覆盖：启动/停止状态事件、失败不广播、评论批次广播、多客户端、连接清理。
- 静态页面可通过 `/` 访问，API 路径不被静态文件抢占。
- `cargo test` 无警告。

## 未验证项

- 真实浏览器启动与登录窗口交互由 024 记录。
