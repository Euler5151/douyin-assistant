# Spec 015 实施计划：修复 ask_stream 历史对话契约问题

- [x] 新增失败用例：history 含非 dict 元素时 ask_stream 不应崩溃
- [x] 最小实现：遍历时跳过非 dict 条目，保留原白名单过滤逻辑
- [x] 全量回归、spec 同步、提交并推送

## 验证记录

- 失败用例：`tests/ai/test_ai_edges.py::TestAskStreamMessages::test_history_skips_non_dict_entries`，修复前抛 `AttributeError: 'str' object has no attribute 'get'`。
- 修复后 `python -m pytest -q` 全量通过，既有 history 过滤断言未改动。
- 实现位置：`app/ai_service.py` 的 `DeepSeekProvider.ask_stream`，遍历 history 时先执行 `isinstance(item, dict)` 检查再读取 role/content。
