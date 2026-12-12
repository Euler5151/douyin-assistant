# Spec 017：后端全量模块重构

## 背景

Spec 014-016 已完成后端特征测试基线：385 条测试通过，`app` 覆盖率 100%。以此为安全网，按 AGENTS 3.7「特征测试先行」进入重构阶段。

当前后端 14 个模块平铺在 `app/`，主要问题：

- 超长文件：`collector.py` 631 行、`main.py` 491 行、`report.py` 360 行，其中包含大段页面脚本、路由与多套渲染逻辑。
- 重复逻辑：JSONL 容错读取在 `storage.py` 与 `transcript.py` 各写一份；按 id 去重在 `insights.py` 与 `report.py` 各写一份；采集健康状态的字段骨架在 `_empty_health` 与 `_format_health` 各写一份。
- 职责混杂：`main.py` 同时承担应用装配、连接管理、API 路由、WebSocket 与静态挂载；`ai_service.py` 同时包含提供商与证据检索。

## 目标

在行为完全不变的前提下，按职责拆分与去重：

1. 提取共享工具：JSONL 历史读取、评论去重。
2. 拆分 `main.py`：连接管理器、API 路由包、路由辅助函数；`main.py` 只保留应用装配与生命周期。
3. 拆分 `collector.py`：页面脚本与启动参数移到独立模块，类保留在 `app.collector`。
4. 拆分 `report.py`：Markdown、HTML、CSV 渲染器各自独立，`app.report` 保留公共入口。
5. 拆分 `ai_service.py`：证据检索独立模块，提供商保留在 `app.ai_service`。
6. 其余模块（config、models、storage、transcript、insights、actions、query、evaluation、cli）按同一标准审查：仅在存在真实重复或职责混杂时调整。

## 契约约束（仅内部重构）

- HTTP API 路径、请求/响应字段、状态码与文案不变。
- WebSocket 消息结构与连接行为不变。
- 前端静态文件与接口调用不变。
- 现有模块导入路径与公开符号不变：`app.main`（app、ConnectionManager、_on_comments_batch、_collector_warning）、`app.collector`（DouyinCollector、LAUNCH_ARGS）、`app.report`（build_report_data、render_markdown、render_html、build_comments_csv、build_actions_csv、ReportService）、`app.ai_service`（select_evidence、question_terms、evidence_snippet、build_evidence_text、AIService、DeepSeekProvider、create_provider）等，通过重导出保持可用。
- 385 条特征测试的断言不改动；如测试仅因模块移动而需要调整导入，必须保持断言原文。

## 非目标

- 不新增业务功能，不调整提示词、选择器、文案与配置默认值。
- 不引入新依赖，不改变数据文件格式。
- 不做性能优化（除非拆分本身消除重复计算）。

## 验收标准

- 每个阶段完成后 `python -m pytest -q` 全部通过，`pytest --cov=app` 覆盖率保持 100%。
- 既有测试断言零修改；`spec_sync --check` 通过。
- 最终模块结构：单文件不超过约 400 行（测试与配置除外），重复逻辑只保留一处。
- 每个阶段单独提交，提交信息带 spec 017 编号。

## 验证范围与未验证项

- 验证依赖现有特征测试与测试替身；真实浏览器采集与真实模型调用不在本规格验证范围。
- 页面脚本只做搬移，不重新校准选择器。
