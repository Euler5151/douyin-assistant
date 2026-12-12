# Spec 008 实施计划：代码审查修复（第三批）

> 备注：全部任务已完成并验证

- [x] 报告 timestamp 转义（洞察卡片与证据区两处）
- [x] CommentStore/TranscriptStore 新增 restore()，启动恢复不再访问私有属性
- [x] _on_comments_batch 索引写入移入工作线程
- [x] SearchIndex 记录来源指纹，CLI 查询跳过未变化的全量重建
- [x] removed=false 时提示此前未标记，而非“已取消标记”
- [x] chatHistory 增加 MAX_CHAT_HISTORY 上限裁剪
- [x] tab aria-controls/tabpanel/方向键切换，toasts aria-live
- [x] loadInsights 前清空 insightActionMap
- [x] 全量回归 269 passed，spec_sync --check 通过
- [x] 浏览器抽查：方向键左右切换视图正常，aria-controls/tabpanel/aria-live 到位，控制台无错误
