# 计划 021：Rust 洞察、行动与报告

## 任务

- [x] 移植洞察规则、窗口过滤、去重与 id 生成。
- [x] 用 `insights.json` 黄金夹具比对洞察输出。
- [x] 移植行动队列 schema、upsert、筛选、计数与删除。
- [x] 移植报告数据汇总与 Markdown 渲染，逐字比对黄金夹具。
- [x] 移植 HTML 渲染与转义，逐字比对黄金夹具。
- [x] 移植 CSV 导出（BOM、CRLF、公式前缀防护），比对黄金夹具。
- [x] 实现下载文件解析与目录穿越拒绝。
- [x] 契约测试 insights/actions/report 用例通过。

## 验证证据

- 洞察：`insights_all.json` 与 `insights_15m.json` 结构和 pretty 文本均一致；7 条洞察顺序、id、来源完全匹配。
- 报告：`report.md`、`report.html` 逐字一致；`comments.csv`、`actions.csv` 逐字一致。
- 行动：`core_edges` 行动生命周期测试通过；契约测试 insight 状态附加、筛选、删除通过。
- 下载：缺失文件与目录穿越均返回 404；契约测试通过。
