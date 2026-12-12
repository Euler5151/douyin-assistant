# Spec 014 实施计划：后端特征测试基线

- [x] 行为盘点：按模块列出对外入口、输入输出、副作用与错误分支
- [x] 覆盖率基线：运行 pytest --cov=app 并记录各模块百分比
- [x] 补 config/models/storage/transcript 特征测试
- [x] 补 query/insights/actions/report 特征测试
- [x] 补 ai_service/collector/evaluation/cli 特征测试
- [x] 补 main 路由与 WebSocket 未覆盖分支
- [x] 全量回归、spec 同步、提交并推送

## 覆盖率记录

基线（补测试前）：

| 模块 | 覆盖率 |
| --- | --- |
| app 总计 | 87% |
| collector.py | 44% |
| cli.py | 78% |
| transcript.py | 86% |
| ai_service.py | 89% |

完成后（379 条测试全部通过）：

| 模块 | 覆盖率 |
| --- | --- |
| app 总计 | 99% |
| config/models/main/query/report/actions/insights/storage/evaluation/cli/ai_service/transcript | 100% |
| collector.py | 94% |

## 新增与补充的测试文件

- tests/collector/test_collector_lifecycle.py：采集器启动/停止、健康状态、登录窗口、诊断快照、音频回调与容器等待。
- tests/core/test_transcript_edges.py：转写历史容错、响应文本提取、ASR 错误文案与服务状态流转。
- tests/core/test_query_helpers.py：索引路径、空批次、计数、行转模型与时间格式化。
- tests/core/test_storage.py（补充）：历史文件读取 OSError。
- tests/ai/test_ai_edges.py：分词、证据检索、片段截断、客户端缺失与提示词契约。
- tests/ai/test_insights.py（补充）：时间解析、问题归一化、按 id 去重与无效窗口。
- tests/ai/test_ai_provider.py（补充）：DeepSeek 客户端首次创建与缓存。
- tests/reporting/test_report_branches.py：高频词章节、行动行、无证据文案与非法格式。
- tests/reporting/test_actions.py（补充）：数据库路径属性与非法状态。
- tests/api/test_api_error_paths.py：采集警告文案、监控中登录拒绝、非法日期与导出失败。
- tests/api/test_api_monitoring.py（补充）：应用退出时停止运行中的采集器。
- tests/tooling/test_cli_output.py：CLI 文本输出、非法日期返回码与模块入口。
- tests/tooling/test_evaluation.py（补充）：误报计入 fp。

## 未覆盖与现状备注

- collector.py 552-582：`_ensure_browser` 真实启动 Microsoft Edge，需真实环境，不在本规格单测范围。
- `ask_stream` 的 history 参数按契约要求 list[dict]；传入字符串等非法元素会抛 AttributeError，属调用方违反契约，特征测试不覆盖该输入，本次不修复。
- 特征测试锁定当前行为，未修改任何业务代码与既有断言。
