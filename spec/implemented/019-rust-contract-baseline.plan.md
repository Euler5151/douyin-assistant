# 计划 019：契约测试与黄金夹具

## 任务

- [x] 编写 `tests/contract/` 进程启动夹具：临时工作区、种子数据、端口分配、就绪等待与退出清理。
- [x] 编写 Mock OpenAI 兼容服务器，支持记录请求体与可控 SSE 分片。
- [x] 编写 HTTP 契约测试：status、health、start/stop 校验、comments、query、insights、actions、report/export/download、transcript。
- [x] 编写 SSE 契约测试：元信息、证据来源、增量、完成、证据不足、历史透传。
- [x] 编写 WebSocket 契约测试：连接初始状态与心跳。
- [x] 生成黄金夹具：`insights.json`、`evidence.json`、报告 Markdown/HTML、评论/行动 CSV、`evaluation.json`。
- [x] 在 Python 后端运行契约测试与 385 条既有测试，确认全部通过。
- [x] Rust 后端完成后，用同一套契约测试与黄金夹具回归。

## 验证证据

- 契约测试（Python）：61 passed。
- 契约测试（Rust）：61 passed；release 二进制再次 61 passed。
- 黄金夹具：`server/tests/golden/` 共 8 个文件，由 `scripts/generate_golden.py` 从 Python 现状生成。
- 黄金夹具比对：Rust `golden_parity` 6 条测试全部通过，报告 Markdown/HTML、CSV、洞察、证据与评测输出逐字一致。
- 测试隔离：契约测试只使用临时工作区，不读写项目真实 `data/` 与 `browser_data/`。
