# 抖音直播间评论助手

监听任意抖音直播间（`https://live.douyin.com/<房间号>`）的观众弹幕评论，实时展示在本地 Web 页面；监听一段时间后，可基于评论记录向 AI 助理（DeepSeek）提出任何问题，如"大家最关心什么""总结直播氛围"。

## 环境要求

- Python 3.10+
- Microsoft Edge（采集器通过 `channel=msedge` 启动）
- DeepSeek API Key（仅 AI 问答需要）
- DashScope API Key（仅主播语音转写需要）

## 功能

- 输入直播间地址，一键开始 / 停止监听（Playwright 浏览器自动化，非接口逆向）
- 新评论通过 WebSocket 实时推送到页面，支持暂停滚动、历史回填
- 评论落盘 `data/comments.jsonl`，重启不丢
- AI 助理基于评论记录流式回答任意问题（DeepSeek `deepseek-chat`）
- 本地评论查询 API 与 CLI，支持关键词、昵称、时间、意图与房间号筛选
- 合成黄金集评测：意图 precision/recall 与证据命中率
- 主播语音转写（桌面端）：静音捕获直播间音频，使用通义 `qwen3-asr-flash` 转成文字并保存到本地

## 安装

```bash
python -m pip install -r requirements.txt
# 采集器使用系统已安装的 Microsoft Edge（channel=msedge），无需下载 Chromium
cp .env.example .env   # Windows 可用 copy .env.example .env，然后填入 DEEPSEEK_API_KEY
```

## 使用

```bash
python run.py
# 打开 http://127.0.0.1:8765
# 1. 在输入框粘贴直播间地址（已预填一个测试样例），点"开始监听"
# 2. 会弹出一个 Edge 窗口打开该直播间（必须是有头模式：
#    实测无头模式下抖音不渲染弹幕，详见 spec/002）
# 3. 未登录即可采集观众评论；若想持久化登录状态，可在该窗口扫码登录一次
#    （登录数据保存在 browser_data/，之后无需重复登录）
# 4. 页面实时滚动展示评论；随时在底部对话框向 AI 提问
```

## 项目结构

```
AGENTS.md              # 会话协作、规格与进度同步规范
app/                   # 应用代码
├── config.py          # 配置：dotenv、选择器候选、路径
├── models.py          # 数据契约（Comment 等）
├── collector.py       # Playwright 采集器（MutationObserver + 去重）
├── storage.py         # 评论存储（内存 + JSONL 落盘）
├── ai_service.py      # DeepSeek 流式问答
├── main.py            # FastAPI 路由 + WebSocket
└── static/index.html  # 前端单页
spec/                  # 规格文档
├── README.md          # 规格与进度索引（自动生成）
└── plans/             # 各规格的实施计划
scripts/               # 维护脚本（规格与进度同步）
tests/                 # pytest 测试
course_materials/      # 合成评论、评估案例与记录模板
.trae/                 # TRAE 项目规则与方法 Skill
```

## 开发与测试

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python scripts/spec_sync.py --check   # 校验规格、计划与进度索引是否同步
python -m app.cli query --q 价格 --json
python -m app.cli eval
```

## spec/ 规格文档目录

所有需求与设计以规格文档（spec）形式沉淀管理：

- 命名规范：`NNN-slug.md`，编号三位递增（如 `001-live-comment-assistant.md`）
- 每次需求变更、功能新增、技术方案调整，均新增一份 spec 文档，历史版本保留不删
- 当前已有：
  - `001-live-comment-assistant.md`（初始规划，含测试样例直播间地址）
  - `002-dom-selector-calibration.md`（弹幕区 DOM 选择器实测校准结论）

## 合规提示

本项目仅供学习与研究，请遵守抖音用户协议及相关法律法规，勿用于商业抓取或任何侵犯他人权益的用途。应用不会向直播间发送回复，采集数据只保存在本地 `data/comments.jsonl`。

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
