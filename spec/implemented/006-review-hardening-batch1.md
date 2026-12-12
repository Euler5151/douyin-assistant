# Spec 006：代码审查修复（第一批）

> 备注：事后补登规格，修复与验证先于本文档完成

## 背景

对未提交改动做代码审查后发现 2 项 HIGH 与 3 项优先 MEDIUM 问题。修复已在规格编写前完成并通过测试，本规格按“历史只增”原则补登，记录问题、修复方式与验证证据。

## 修复清单

1. 评论重复插入（HIGH）：`connectWS()` 与 `backfill()` 并行，WS 已推送的评论会被 `/api/comments` 快照再次插入。修复为 `addComment` 按评论 id 去重（`seenCommentIds`），列表裁剪到 `MAX_DOM` 时同步重建集合；无 id 的评论保持原行为。
2. AI 面板折叠头键盘不可操作（HIGH）：折叠头由 `<div>` 改为 `<button type="button">`，补 `aria-expanded` / `aria-controls="aiBody"`，新增 `syncAiExpanded()` 在点击与移动端默认收起两条路径同步状态；CSS 重置按钮默认样式，视觉不变。
3. WS 初始状态帧契约不一致（MEDIUM）：初始帧由裸 `StatusResponse` 改为 `{"type":"status","data":{...}}`，与 start/stop 广播一致；前端分发逻辑未改。此项为接口约定变更，已同步更新 `tests/test_websocket.py`。
4. 转写列表无容量上限（MEDIUM）：新增 `MAX_FRONTEND_TRANSCRIPTS = 200`（config.py）与前端 `MAX_TRANSCRIPT`，初始化截断、追加超限时裁剪最旧片段并重绘。
5. CSV 公式注入（MEDIUM）：新增 `report._csv_cell()`，单元格以 `=`、`+`、`-`、`@`、制表符或回车开头时加前缀单引号，评论与行动两份导出统一走该函数。

## 验收标准

- 上述 5 项均有对应测试，且测试先于实现失败、实现后通过。
- 全量 `python -m pytest -q` 通过；`python scripts/spec_sync.py --check` 通过。
- 页面真实加载无控制台错误，折叠头可 Tab 聚焦、Enter/空格切换且 `aria-expanded` 同步。

## 验证记录

- 第一批（去重 + 折叠头）：新增 4 条测试先红后绿，全量 248 passed；浏览器实测折叠头键盘操作与 aria 同步通过，控制台为空。
- 第二批（WS 信封 + 转写上限 + CSV）：新增 2 条 CSV 注入测试与 1 条转写上限测试，更新 2 处 WS 断言，全量 251 passed；浏览器回归通过，主播页 6 条转写显示正常。

## 未验证项

- 真实直播间中 WS 推送与回填同时命中的竞态未复现，去重逻辑由静态测试覆盖代码路径。
- WS 首帧的具体格式未在历史规格中定义，本次仅同步测试契约，未新增独立接口规格。
