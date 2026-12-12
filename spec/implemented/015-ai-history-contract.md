# Spec 015：修复 ask_stream 历史对话契约问题

## 背景

`app/ai_service.py` 的 `DeepSeekProvider.ask_stream` 接受 `history: list[dict] | None`，遍历时直接调用 `item.get("role")`。历史对话来自 `POST /api/ask` 的客户端输入；当服务层直接收到非 dict 元素（如字符串、None）时，会抛出 `AttributeError: 'str' object has no attribute 'get'`，导致整个流式回答中断。

该函数对 role 不在白名单、content 非字符串的条目已经按“跳过”处理，唯独非 dict 元素会崩溃，过滤行为不一致。

## 目标

- `ask_stream` 遍历 history 时跳过非 dict 元素，不再抛出 AttributeError。
- 保留现有 role 白名单（user/assistant）与 content 必须为字符串的过滤逻辑，合法历史消息的顺序与内容不变。

## 非目标

- 不修改 `AskRequest` 的 Pydantic 模型与 API 契约。
- 不对缺失 role/content 的字典条目做补全或猜测。
- 不调整提示词结构、证据检索与流式输出逻辑。

## 验收标准

- 新增测试覆盖 history 含字符串、None 等非 dict 元素时正常返回，且这些元素不进入模型消息。
- 既有 `test_history_filters_invalid_entries` 等断言保持不变并通过。
- 全量 `python -m pytest -q` 通过，`python scripts/spec_sync.py --check` 通过。

## 验证范围与未验证项

- 本规格只验证服务层对非法 history 元素的容错；真实 DeepSeek 调用不在验证范围。
