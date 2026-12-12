# Spec 003 实施计划

对应规格：[spec/003](003-ui-redesign.md)
> 备注：P0–P3 与交互验证全部完成
范围：前端 `app/static/index.html`；如确认拆分，再新增 `app/static/styles.css` 与 `app/static/app.js` 并同步更新静态契约测试。

## 约束

- 不修改后端 API、采集器、AI 服务、存储与数据契约。
- 保持 `tests/test_frontend_static.py` 现有契约：指定元素 id 与 `const MAX_DOM = 500;`。
- 不引入前端框架、构建步骤或外部 CDN。
- 每个阶段结束运行 `python -m pytest -q`，并截取 1440×900 与 390×844 两个视口。

## 阶段 0：基线与视觉系统

- [x] 运行现有测试，确认基线通过；记录当前桌面与移动端截图。
- [x] 在 `:root` 落地 spec/003 设计令牌，统一字体、字号、间距与圆角。
- [x] 移除渐变文字/背景、霓虹发光、脉冲与闪烁；替换 emoji 为内联 SVG。
- [x] 重做顶部控制条、状态胶囊、头像、空状态与 `:focus-visible`。
- [x] 验收：AC-3、AC-8；静态契约测试通过。

## 阶段 1：布局与评论流

- [x] 桌面端改为双栏网格；移动端改为单栏并加入 AI 底部抽屉。
- [x] 评论流工具栏：搜索、用户筛选、自动滚动开关。
- [x] 同一昵称 30 秒内的连续评论分组；新评论提示按钮；历史回填骨架屏。
- [x] 保留 `stream`、`scrollToggle`、`emptyState` id 与 `MAX_DOM` 常量。
- [x] 验收：AC-1、AC-2、AC-5、AC-6。

## 阶段 2：AI 面板

- [x] 实现安全的有限 Markdown 渲染，禁止 HTML 注入。
- [x] 增加复制、停止生成（AbortController）与重试上一个问题。
- [x] 增加建议问题 chips、SSE `truncated` 提示与气泡内错误重试。
- [x] 保留 `aiCard`、`aiBody`、`question`、`askBtn` id。
- [x] 验收：AC-7。

## 阶段 3：可选优化（已完成）

- [x] 轻量虚拟化：评论分组启用 `content-visibility`，保留 `MAX_DOM` 与现有测试。
- [x] 浅色主题：跟随系统初始值，手动切换后持久化。
- [x] 评论导出：按当前筛选导出 CSV，包含昵称、内容与时间。
- 说明：已完成，不阻塞阶段 0–2。

## 回归检查

- [x] `python -m pytest -q` 全绿。
- [x] 1440、1280、390 三个宽度截图，无水平滚动。
- [x] Tab 顺序、Enter/Shift+Enter、复制反馈、停止生成均可操作。
- [x] 模拟 `prefers-reduced-motion`，无持续性动画。
- [x] 浏览器控制台无错误。

## 2026-12-09 交互验证记录

- Tab 顺序：URL 输入框 → 开始监听 → 采集状态 → 切换主题 → 评论/主播/洞察/行动标签 → 导出 → 搜索评论，无焦点陷阱。
- Shift+Enter：输入框保留换行且不发送；Enter 正常发送并清空输入框。
- 复制：点击回答下方“复制”出现“已复制回答”提示。
- 停止生成：流式回答时按钮变为“停止”，点击后按钮复位，回答长度不再增长。
- reduced-motion：`matchMedia('(prefers-reduced-motion: reduce)').matches=true`，`scroll-behavior=auto`，页面无 animation/transition 残留。
- 控制台：无错误。

## 未决事项

- 是否拆分内联 CSS/JS；默认保持单文件。
- AI 回答引用原始评论需要后端来源契约，另立规格。
