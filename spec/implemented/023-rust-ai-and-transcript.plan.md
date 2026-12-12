# 计划 023：Rust AI 问答与语音转写

## 任务

- [x] 移植证据检索与黄金夹具 `evidence.json` 比对。
- [x] 实现 DeepSeek HTTP 流式客户端与 SSE 事件序列。
- [x] 用 Mock OpenAI 编写 SSE 契约测试（Python 与 Rust 双跑）。
- [x] 实现 DashScope ASR HTTP 客户端与响应解析。
- [x] 实现转写存储、状态机与广播。
- [x] 实现转写三个接口与固定错误文案。
- [x] Rust 单元测试覆盖证据、SSE、ASR 解析与状态转换。
- [x] 契约测试转录与 SSE 用例通过。

## 验证证据

- 证据：`evidence.json` 中 7 个问题的来源 id 与充分性全部一致。
- SSE：契约测试验证 meta/delta/done 序列、证据排序、历史透传、证据不足短路、无评论错误；Python 与 Rust 均通过。
- 转写：`transcript_flow` 2 条通过；Mock DashScope 返回文本后写入片段，静音分片被忽略，停止后状态为 `stopped`。
- 错误文案：未监听、未配置 DASHSCOPE_API_KEY 与契约/规格一致。
- 真实 DeepSeek、DashScope 调用未验证。
