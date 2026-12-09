# Spec 002：弹幕区 DOM 选择器实测校准

> 状态：已完成
> 创建日期：2026-10-12
> 前置：spec/001

## 背景

spec/001 中的采集器最初使用"猜测型"候选选择器。本次通过打开真实直播间（测试样例 + 用户提供的 https://live.douyin.com/278228793217）进行 DOM 实测，完成选择器校准。

## 实测结论

### 1. 弹幕区真实 DOM 结构（2026-10-12 版本）

```
div.webcast-chatroom
└─ div.webcast-chatroom___list          ← 列表容器（注意：页面有 2 个同名容器，取第一个）
   └─ div[data-index="N"]               ← 虚拟化列表项包裹
      └─ div.webcast-chatroom___item.webcast-chatroom___item_new
         ├─ span(等级徽章、粉丝牌等图片节点)
         ├─ span.v8LY0gZF "🌈*****："    ← 昵称节点（哈希 class，文本以冒号结尾）
         └─ span.cL385mHb               ← 内容容器（哈希 class）
            ├─ span.webcast-chatroom___content-with-emoji-text "真唱就清唱一句"
            └─ div.webcast-chatroom___content-with-emoji-emoji > img[alt="[赞]"]  ← 表情
```

### 2. 校准后的选择器（已写入 app/config.py 与 collector.py）

- 容器：`.webcast-chatroom___list`
- 评论项：`.webcast-chatroom___item_new` / `.webcast-chatroom___item`
- 昵称提取：内容容器前一个兄弟 span，文本以 `：` 结尾（不依赖哈希 class）
- 内容提取：`[class*="content-with-emoji-text"]` 文本 + `img[alt]` 表情文本（上限 5 个）
- 兜底：直接取 content-with-emoji-text 文本

### 3. 关键发现：必须使用有头浏览器

- **无头模式（HeadlessChrome UA）下抖音不渲染弹幕**，控制台可见 `User doesn't login, prompts: 请登录后进入直播间`。
- 解决方案（已实现于 collector.py）：
  - `headless=False` 有头模式
  - `--disable-blink-features=AutomationControlled`
  - init script 掩码 `navigator.webdriver`
- **未登录状态即可看到观众评论**（"需先登录，才能开始聊天"仅限制发言），采集评论无需登录抖音账号。

## 验证结果

- 有头模式 + webdriver 掩码下，监听 `https://live.douyin.com/278228793217` 20 秒采集 77 条评论，昵称/内容/表情均正确解析。
- AI（DeepSeek）基于该评论记录流式回答"观众最关心的话题"，回答准确（真唱/对口型争论）。

## 2026-12-09 复测补充

- 活跃直播间在未登录状态下，聊天区只显示“需先登录，才能开始聊天”，不渲染观众评论。
- 原 `.webcast-chatroom___list`、`.webcast-chatroom___item` 等 class 在当前页面 DOM 中已不存在，页面改用哈希 class。
- 因此本校准结论只对应 2026-10-12 的页面版本；恢复真实采集需先登录抖音并重新校准选择器，另行建立规格与计划，不纳入 spec/003 的界面优化范围。
