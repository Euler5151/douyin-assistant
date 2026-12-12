# Spec 001：抖音直播间评论助手（Live Comment Assistant）

> 验证：核心功能已完成；后续变更见 spec/002–005。
> 创建日期：2026-10-12

## 产品概述

一个抖音直播间评论助手（全新项目）：用户在本地 Web 页面输入抖音直播间网址，系统用浏览器自动化打开该直播间实时捕获观众弹幕评论，并在页面上实时滚动展示；监听一段时间后，用户可在底部对话框就评论记录向 AI 助理（DeepSeek）提出任何问题并获得回答。

## 核心功能

- **监听控制**：输入直播间 URL，一键开始/停止监听，页面显示监听状态与已收集评论数
- **实时评论流**：新评论（昵称、内容、时间）通过 WebSocket 实时推送到页面，自动滚动展示，支持暂停滚动与历史回填
- **AI 评论助理**：基于已收集的全部评论记录回答用户提问（如"大家最关心什么问题""总结一下直播氛围"等任意问题）
- **数据留存**：评论在内存中累积并落盘 JSONL 文件，防止丢失；AI 提问时自动处理超长评论记录的截断策略
- **登录容错**：自动隐藏抖音登录弹窗遮罩；支持用户手动登录一次后持久化浏览器状态，避免重复登录

## 技术栈

- **语言/运行时**：Python 3.10+
- **浏览器自动化**：Playwright（Python 版），持久化用户数据目录，headless=False
- **后端**：FastAPI + uvicorn（REST API + WebSocket 推送）
- **AI 服务**：DeepSeek 官方 OpenAI 兼容接口（`https://api.deepseek.com`，模型 `deepseek-chat`），通过 openai SDK 调用
- **配置**：python-dotenv 加载 `DEEPSEEK_API_KEY` 环境变量
- **前端**：单个静态 `index.html`（原生 HTML/CSS/JS，无构建步骤，WebSocket 实时更新）
- **存储**：内存列表 + JSONL 文件追加落盘

## 实现方案

整体为"采集器 → 服务端 → 浏览器页面"三段式单向数据流：

```mermaid
flowchart LR
    A[抖音直播间页面<br/>Playwright 持久化浏览器] -- MutationObserver 捕获新弹幕 --> B[Collector 采集器<br/>选择器容错+去重]
    B --> C[CommentStore<br/>内存 + JSONL 落盘]
    C -- WebSocket /ws/comments --> D[index.html 前端<br/>实时弹幕流]
    D -- POST /api/ask --> E[AI Service<br/>DeepSeek]
    C -- 评论记录注入 Prompt --> E
    E -- 回答 --> D
```

### 关键技术决策

1. **DOM 监听用 MutationObserver 而非轮询**：在页面内注入 JS 监听弹幕容器子节点变化，性能好、无轮询开销；选择器做成候选列表（多个备选 class），首个命中的生效，增强对抖音改版的容错。去重以"昵称+内容+出现序号"哈希为 key。
2. **Playwright 持久化上下文（launch_persistent_context）**：用户数据目录持久保存在项目下，登录一次后免重复登录；启动后自动注入 CSS 隐藏登录遮罩弹窗。
3. **AI 上下文管理**：提问时将评论记录序列化为"昵称: 内容"列表注入 system prompt；超过阈值（按字符数估算）时保留最近 N 条并向用户提示已截断，MVP 不做分批摘要（YAGNI），结构上预留接口。
4. **WebSocket 广播**：Collector 在 asyncio 回调中把新评论同时写入 Store 并广播给所有连接的 WebSocket 客户端；前端刷新时通过 `GET /api/comments` 回填历史。
5. **单一 uvicorn 进程内运行 Playwright**：Collector 在独立 asyncio 任务中管理浏览器生命周期，`/api/stop` 优雅关闭页面与浏览器，避免孤儿进程。

## 实现要点

- **采集器健壮性**：页面加载后等待弹幕容器出现（超时给出明确错误提示到前端）；若候选选择器全部失效，记录 warning 日志并提示用户"抖音页面结构可能已变更"。
- **性能**：弹幕高频时在 Collector 侧做小批量聚合（如每 200ms flush 一次队列）再广播；前端 DOM 插入超过 500 条时移除最早节点。
- **日志**：标准 logging，INFO 记录采集条数汇总，WARNING 记录异常，绝不打印 API Key。
- **安全**：`.env` 加入 `.gitignore`；DeepSeek 客户端启动时校验 key 存在。
- **合规**：仅供个人学习研究，需遵守抖音用户协议。

## 架构设计

```
douyin_assistant/
├── spec/                     # 规格文档目录，NNN-slug.md 编号递增
├── requirements.txt
├── .env / .env.example       # DEEPSEEK_API_KEY
├── README.md
├── run.py                    # 启动入口
└── app/
    ├── config.py             # Settings：dotenv、选择器候选、路径常量、测试样例 URL
    ├── models.py             # Comment / StartRequest / AskRequest
    ├── collector.py          # DouyinCollector：Playwright 采集器
    ├── storage.py            # CommentStore：内存 + JSONL
    ├── ai_service.py         # AIService：DeepSeek 流式问答
    ├── main.py               # FastAPI 路由 + WebSocket
    └── static/index.html     # 单页前端
```

```python
# 核心数据契约
class Comment(BaseModel):
    id: str            # 去重 key 的哈希
    nickname: str
    content: str
    timestamp: str     # ISO 格式采集时间

class DouyinCollector:
    async def start(self, live_url: str, on_batch) -> None: ...
    async def stop(self) -> None: ...

class AIService:
    async def ask_stream(self, question: str, comments_text: str, history: list[dict]) -> AsyncIterator[str]: ...
```

## 视觉设计

深色直播间主题，玻璃拟态 + 抖音品牌红（#FE2C55）青（#25F4EE）双色。页面自上而下：

1. **顶部控制条**：毛玻璃导航栏，应用标识（红青渐变文字）、URL 输入框（默认预填测试样例）、开始/停止按钮（运行中红色脉动）、状态徽章与评论计数。
2. **实时弹幕流区**（约 60% 屏高）：深色卡片滚动列表，圆形首字头像、彩色昵称、时间灰字、淡入动效、自动滚动开关、空状态引导。
3. **AI 对话面板**（约 35% 屏高，可折叠）：气泡式对话（用户红调 / AI 青调），AI 回答流式渲染 + 打字光标。
4. **反馈**：Toast 通知、WebSocket 断线指数退避重连、连接状态小圆点。

## 测试样例

DOM 选择器调研与端到端联调使用以下测试直播间地址（用户提供）：

```
https://live.douyin.com/4847296588?anchor_id=80697682835978&category_name=all&is_vs=0&page_type=main_category_page&vs_ep_group_id=&vs_episode_id=&vs_episode_stage=&vs_season_id=
```

> 注意：测试样例仅用于验证，功能上支持**任意**抖音直播间地址（`https://live.douyin.com/<房间号>`）贴入即可监听，不锁死单一直播间。
