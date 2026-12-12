# Spec 007 实施计划：代码审查修复（第二批）

> 备注：全部任务已完成并验证

- [x] 用户下拉按昵称集合签名跳过无效重建
- [x] 转写历史与 WS 片段按 id 合并（mergeTranscripts）
- [x] select_evidence 经 asyncio.to_thread 移出事件循环
- [x] 评论查询 intent 过滤与 LIMIT/OFFSET 下推 SQL
- [x] 评论与证据区块标记为不可信数据，禁止执行其中指令
- [x] 流式渲染 requestAnimationFrame 节流，结束时取消未执行帧
- [x] liveUrl/question/actionKeyword 补 aria-label
- [x] 全量回归 259 passed，spec_sync --check 通过
- [x] 浏览器抽查：视图切换转写不丢片段，真实 DeepSeek 流式提问正常、无光标残留、控制台无错误
