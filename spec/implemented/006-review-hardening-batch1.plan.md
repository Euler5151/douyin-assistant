# Spec 006 实施计划：代码审查修复（第一批）

> 备注：全部任务已完成并验证

- [x] 评论按 id 去重，裁剪时同步重建去重集合
- [x] AI 折叠头改为 button，补 aria 属性与状态同步
- [x] WS 初始帧统一为 {type, data} 信封并更新测试契约
- [x] 转写列表新增 MAX_TRANSCRIPT 上限与裁剪
- [x] CSV 导出公式注入防护（_csv_cell）
- [x] 全量回归 251 passed，spec_sync --check 通过
- [x] 浏览器验证折叠头键盘操作与 WS 首帧回归，控制台无错误
