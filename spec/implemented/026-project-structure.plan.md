# 计划 026：重构后的项目结构与演进规划

## P1：拆分接近上限的文件

- [x] 把 `server/src/api/mod.rs` 拆分为 `mod.rs` 与 monitoring/comments/actions/reports/ask/transcript/ws 子模块。
- [x] 把 `server/src/collector/cdp.rs` 拆分为生命周期、浏览器、评论、健康、音频子模块。
- [x] 保持 HTTP/WS/SSE 契约、错误文案、采集器去重与批处理语义不变。
- [x] 61 条契约测试对 Python 与 Rust 双跑通过。
- [x] `cargo test` 通过，`cargo check --all-targets` 无警告，`cargo build --release` 成功。
- [x] `python scripts/spec_sync.py --check` 通过，并把本规格移动到 `spec/implemented/`。

## 后续规格（不在本计划内）

- P2：前端资源独立，需要新增规格并得到用户明确授权。
- P3：Python 参考实现退役，需要新增退役规格并得到用户明确授权。
- P4：`cargo install --path server` 与安装后 `--base-dir` 启动验证，另行执行。

## 验证证据

- 契约测试：Python 后端 61 passed；Rust 后端 61 passed。
- Rust 测试：29 passed（采集器单元 3、CLI 5、数据层 9、黄金夹具 6、服务流程 4、转写流程 2）。
- 编译：`cargo check --all-targets` 无警告；`cargo build --release` 成功。
- 拆分后行数：`api/mod.rs` 157，最大 API 子模块 137；`collector/cdp.rs` 285，最大采集器子模块 261，均低于 400 行。
- 全量 Python 回归：446 passed（385 既有 + 61 契约）。
- 原有源代码与文档未修改；仅 `spec/README.md` 由同步工具重新生成。
