# Spec 020：Rust 数据核心（存储、查询、CLI 与评测）

## 背景

评论存储、本地查询索引、CLI 查询与黄金集评测是 Rust 后端的基础能力，也是洞察、报告与 AI 问答的输入。迁移必须保持数据文件格式与查询语义兼容。

## 目标

1. Rust 实现配置加载、数据模型、JSONL 容错读取、评论内存存储。
2. Rust 实现 SQLite 本地查询索引，表结构与 Python 版本兼容。
3. Rust 实现 `query`、`insights`、`eval` 命令行能力与文本/JSON 输出。
4. Rust 实现黄金集评测指标，与 Python 输出一致。

## 功能契约

### 配置

- 从项目根目录 `.env` 加载，环境变量优先于 `.env`。
- 支持 `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL`、`AI_PROVIDER`、`DASHSCOPE_API_KEY`、`DASHSCOPE_ASR_MODEL`、`DASHSCOPE_ASR_LANGUAGE`、`DASHSCOPE_BASE_URL`。
- 路径默认值：`data/comments.jsonl`、`data/transcripts.jsonl`、`data/search.db`、`data/actions.db`、`data/reports/`、`data/diagnostics/`、`browser_data/`。
- 选择器候选、登录提示、不可用提示、洞察关键词、负面关键词、高频停用词、行动状态文案、音频参数与 Python `app/config.py` 完全一致。
- 基准目录取进程当前工作目录，允许通过命令行 `--base-dir` 覆盖；契约测试用临时目录隔离数据。

### 模型与校验

- `Comment`：`id`、`nickname`（默认空串）、`content`、`timestamp`。
- `TranscriptSegment`：`id`、`text`、`started_at`、`ended_at`、`created_at`、`source`（默认 `qwen3-asr-flash`）。
- `StartRequest.url` 非空；`AskRequest.question` 非空、`history` 默认空数组。
- 行动目标类型限定 `comment`、`insight`；行动状态限定 `pending`、`answered`、`ignored`、`important`。
- 报告格式限定 `markdown`、`html`；导出类型限定 `comments`、`actions`。
- 请求体校验失败返回 422；查询参数枚举非法返回 422；时间解析失败返回 400。

### JSONL

- 文件不存在返回空列表；空行跳过。
- 单行解析失败只记录警告并跳过，不中断恢复。
- 读取失败只记录警告并返回已解析内容。
- 写入逐行追加，UTF-8，中文不转义。

### 评论存储

- 内存列表保存全部评论，追加时同时写 JSONL；落盘失败不影响内存数据。
- `count`、`get_all`、`get_recent(n)`（时间正序）、`get_by_id`（重复 id 返回最后一条）。
- 启动恢复只写内存，不重复落盘、不广播。
- AI Prompt 序列化：`昵称或匿名: 内容` 逐行拼接；超过 24000 字符时从最近评论保留，返回截断标记与固定表头文案。

### 本地查询索引

- 表 `comment_index(id, nickname, content, timestamp, ts_utc, intents, room_id)` 与 `index_meta(key, value)`，索引名称与 Python 相同。
- 写入时计算意图标签（价格、库存、下单、商品、负面）与 UTC 时间戳。
- 查询支持关键词（内容或昵称 LIKE）、昵称精确、时间范围（`ts_utc >= start`、`ts_utc < end`）、意图（JSON 元素匹配）、房间号。
- 排序 `ts_utc IS NULL, ts_utc DESC, id DESC`；总数与分页由 SQL 计算。
- `rebuild` 清空重建；`rebuild_if_needed` 指纹一致时跳过重建且不清空索引。
- `extract_room_id`：从 `live.douyin.com/<数字>` 提取，否则 `unknown`。

### CLI

- `query`：`--q`、`--nickname`、`--start`、`--end`、`--intent`、`--room-id`、`--json`、`--limit`（默认 50，夹取 1..1000）、`--offset`（不小于 0）。
- `insights`：同一组筛选参数，最多取 5000 条后生成全场洞察。
- `eval`：`--file`、`--json`。
- JSON 输出为两空格缩进、中文不转义的 pretty JSON；文本输出格式与 Python 一致。
- 时间非法时向 stderr 输出错误并以退出码 2 结束。

### 评测

- 意图：逐标签 TP/FP/FN、precision、recall、F1、micro 指标、完全匹配准确率、未命中列表。
- 证据：问题命中率、命中明细、充分性。
- 浮点保留四位小数，采用 Python `round` 的银行家舍入语义。

## 非目标

- 不改变索引表结构、不引入 FTS、不修改意图关键词。
- 不新增 CLI 子命令。
- 不修改黄金集内容。

## 验收标准

- 契约测试中的评论读取、查询、洞察查询、CLI 用例在 Rust 后端通过。
- 黄金夹具 `evaluation.json` 与 Rust 输出逐字一致。
- Rust 单元测试覆盖存储边界、JSONL 坏行、索引过滤/排序/分页、时间解析与舍入。
- SQLite 索引可由 Python 版本写入后由 Rust 读取，反向亦然。

## 未验证项

- 大规模评论（十万条以上）性能不在本规格验证范围。
