# 计划 020：Rust 数据核心

## 任务

- [x] 建立 `server/` Rust crate 与模块骨架，配置 `.cargo` 镜像与编译选项。
- [x] 移植配置常量与 `.env` 加载，支持基准目录命令行覆盖。
- [x] 移植数据模型与请求校验。
- [x] 移植 JSONL 容错读取与评论存储，补边界单元测试。
- [x] 移植 SQLite 查询索引，验证与 Python 索引文件互通。
- [x] 移植意图分类与时间解析，验证排序、过滤、分页。
- [x] 移植 CLI `query`/`insights` 输出与退出码。
- [x] 移植黄金集评测，与 `evaluation.json` 黄金夹具一致。
- [x] 运行 `cargo test`，确认无警告。

## 验证证据

- Rust 测试：`cli_contract` 5 条、`core_edges` 9 条全部通过；`cargo check --all-targets` 无警告。
- Python/Rust 索引互通：Python 生成的 `server/tests/fixtures/search_python.db` 被 Rust 读取，关键词 3 条、意图 7 条、房间号 13 条；Rust CLI 生成的 `search.db` 被 Python 读取并返回 `c11,c5,c0`。
- CLI：查询 JSON/文本、洞察 JSON、评测 JSON、非法日期退出码 2 均通过。
- 评测：`evaluation.json` 黄金夹具逐字一致。
