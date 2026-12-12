# Spec 017 实施计划：后端全量模块重构

- [x] 阶段 1：提取共享工具（JSONL 读取、评论去重）并替换重复实现
- [x] 阶段 2：拆分 main.py（连接管理器、API 路由包、路由辅助函数）
- [x] 阶段 3：拆分 collector.py（页面脚本与启动参数）
- [x] 阶段 4：拆分 report.py（Markdown/HTML/CSV 渲染器）
- [x] 阶段 5：拆分 ai_service.py（证据检索）
- [x] 阶段 6：其余模块审查与小步整理
- [x] 全量回归、覆盖率 100%、spec 同步、提交并推送

## 验证记录

- 重构前后 385 条特征测试全部通过，断言零修改；`pytest --cov=app` 覆盖率保持 100%。
- 模块结构变化（行数）：
  - main.py 491 -> 75；新增 app/api/ 路由包（7 个路由文件）、app/connection.py、app/api_utils.py。
  - collector.py 631 -> 396；新增 app/collector_scripts.py，LAUNCH_ARGS 仍从 app.collector 重导出。
  - report.py 360 -> 81；新增 report_common.py、report_markdown.py、report_html.py、report_csv.py，app.report 继续导出 build_report_data、render_markdown、render_html、build_comments_csv、build_actions_csv、ReportService。
  - ai_service.py 240 -> 152；新增 app/evidence.py，app.ai_service 继续导出 select_evidence、question_terms、is_overview_question、evidence_snippet、build_evidence_text。
  - storage.py 与 transcript.py 共用 app/jsonl.py；insights.py 提供 dedup_comments 供 report 复用。
  - cli.py 的 query/insights 合并为共用 _search，重复的日期解析与索引查询只保留一处。
  - 其余模块（actions、config、evaluation、models、query、insights、transcript）审查后保留原结构，仅做上述共享工具替换。
- 公开导入路径、HTTP API、WebSocket 消息与前端调用保持不变。
- 分阶段提交：共享工具、main 拆分、collector 拆分、report 拆分、ai_service 拆分、cli 整理，共 6 个提交。
