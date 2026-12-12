# Spec 023：Rust AI 问答与主播语音转写

## 背景

AI 问答依赖服务端证据检索、DeepSeek 流式接口与 SSE 输出；主播语音转写依赖页面音频分片与 DashScope。两者都是本项目的核心差异化能力，必须保持证据链与状态机行为不变。

## 目标

1. Rust 实现问题分词、意图同义词扩展、概览回退与来源检索。
2. Rust 实现 DeepSeek OpenAI 兼容流式调用与 SSE 事件序列。
3. Rust 实现 DashScope `qwen3-asr-flash` HTTP 调用、转写存储与转写状态机。

## 功能契约

### 证据检索

- 分词：英文数字词（长度至少 2）、中文整词（2-4 字）与相邻二元组；忽略停用词；问题命中意图同义词组时扩展整组。
- 概览问题：包含总结、氛围、整体、概况、关心、讨论、聊、哪些、什么、高频、热点、评价、感受、反馈、问题等关键词。
- 评分：关键词出现在内容中加 `min(字符长度, 4)`，仅出现在昵称中加 1；按分数降序、同分按评论新旧降序；最多 6 条。
- 无命中时：概览问题或带历史上下文回退到最近 6 条；否则返回空并标记证据不足。
- 来源文本：`[C序号] 昵称或匿名（时间戳）：压缩空白后的内容`。
- 来源卡片片段：压缩空白后最多 160 字符，超出追加省略号。

### AI 问答

- 就绪条件：`DEEPSEEK_API_KEY` 非空。
- 请求：`POST <base-url>/chat/completions`，Bearer 鉴权，`stream=true`，`temperature=0.7`，模型取配置。
- 消息顺序：系统提示、评论区块或空提示、证据区块（可选）、合法历史（仅 user/assistant 且 content 为字符串）、当前问题。
- 评论超过 24000 字符时提示模型记录已截断。
- SSE 事件：
  - 无评论：单条 `error`，文案“尚未监听到任何评论，请先开始监听”。
  - 未配置密钥：单条 `error`，文案“DEEPSEEK_API_KEY 未配置，请在 .env 中设置后重启”。
  - 正常：`meta`（`truncated`、`evidence`、`evidence_sufficient`）→ `delta`（`{text}`）→ `done`（`{}`）。
  - 证据不足：`meta` → `delta`（固定“证据不足”文案）→ `done`，不调用模型。
  - 模型或网络错误：`meta` 后输出 `error`，文案以“AI 请求失败：”开头，不输出 `done`。
- 响应头：`text/event-stream`、`Cache-Control: no-cache`、`X-Accel-Buffering: no`。

### 语音转写

- 转写存储：内存列表 + JSONL 追加；恢复只写内存；最近 N 条与总数。
- ASR 请求：`POST <dashscope-base>/api/v1/services/aigc/multimodal-generation/generation`，Bearer 鉴权，模型 `qwen3-asr-flash`，音频以 `data:audio/wav;base64,` 传入，`asr_options.language` 取配置。
- 响应文本：拼接 `output.choices[].message.content[].text` 并去除首尾空白；非 200 视为失败。
- 状态：`idle`、`running`、`stopped`、`error`；字段 `state`、`model`、`last_error`、`started_at`、`updated_at`。
- 开始：已运行直接返回；未监听抛“请先开始监听直播间”；未配置密钥抛“DASHSCOPE_API_KEY 未配置，请在 .env 中设置后重启”；采集器失败进入 `error` 并广播状态。
- 分片处理：非 running/error 忽略；RMS 低于 0.003 忽略；无 WAV 忽略；识别失败进入 `error` 并广播；空文本忽略；成功写入片段并广播 `{type:"transcript", data:{...}}`；从错误恢复后补发状态。
- 片段 id：`md5("开始|结束|文本")` 前 16 位。
- 接口：`GET /api/transcript` 返回 `status`、`segments`、`total`；开始失败返回 200 与 `{ok:false,error,status}`；停止幂等。

## 非目标

- 不修改提示词、温度、模型、证据检索规则与来源数量。
- 不做模型重试、缓存或并发控制。
- 不保存音频；音频只在内存与请求体中出现。

## 验收标准

- 契约测试 SSE 用例在 Python 与 Rust 后端均通过（Mock OpenAI）。
- Rust 单元测试覆盖分词、评分、回退、证据文本、SSE 事件序列、ASR 响应解析与状态机。
- 未配置密钥、无评论、证据不足、流中断等错误分支返回固定文案。

## 未验证项

- 真实 DeepSeek 与真实 DashScope 调用不在自动化范围；真实主播音频与识别质量未验证。
