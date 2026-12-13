# 抖音直播间评论与主播语音助手

本地运行的抖音直播间观察工具：实时采集弹幕评论并在网页中展示，阅读一段时间后可以基于评论记录向 AI 提问；同时支持主播语音转写、规则洞察、行动队列与报告导出。应用只读取直播间内容，不向直播间发送任何回复。

## 功能

- 输入直播间地址，一键开始 / 停止监听（CDP 浏览器自动化，不做接口逆向）
- 新评论通过 WebSocket 实时推送，支持暂停滚动与历史回填
- 评论落盘 `data/comments.jsonl`，重启不丢
- 基于评论记录流式回答任意问题，并给出来源证据链（DeepSeek `deepseek-chat`）
- 本地评论查询索引与 CLI，支持关键词、昵称、时间、意图与房间号筛选
- 规则洞察、行动队列，Markdown / HTML / CSV 报告
- 桌面端主播语音转写：页面音频捕获，经 DashScope `qwen3-asr-flash` 转成文字
- 合成黄金集评测：意图识别 precision / recall 与证据命中率

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Rust 1.85+，Axum、Tokio、chromiumoxide、rusqlite |
| 前端 | 原生 HTML / CSS / JS 单页，不引入框架、构建步骤与外部 CDN |
| 测试与工具 | Python 3.10+，pytest（契约测试与规格同步工具） |

## 目录结构

```text
server/                  Rust 后端（生产实现）
├── src/
│   ├── main.rs          进程入口
│   ├── api/             HTTP / WebSocket / SSE
│   ├── collector/       CDP 采集器与音频捕获
│   └── ...
└── tests/               Rust 黄金、CLI、服务与转写测试
web/index.html           前端单页
spec/                    规格与实施计划（状态即目录）
scripts/spec_sync.py     规格索引生成与校验
tests/                   Rust 契约测试与规格工具测试
course_materials/        合成评论、黄金集与评估资料
legacy/python-backend/   已退役 Python 参考实现，不参与运行
.trae/                   TRAE 规则与技能（项目规则 + 借鉴 ECC 的通用规则）
tools/ecc/               ECC 辅助快照（AI 协作工作流，见 NOTICE.md）
data/                    运行期数据（不提交）
browser_data/            浏览器登录态（不提交）
```

## 环境要求

- Rust 1.85+ 与 Cargo
- Python 3.10+（仅规格同步与契约测试）
- Microsoft Edge（采集器通过 CDP 启动，无需下载 Chromium）
- DeepSeek API Key（仅 AI 问答需要）
- DashScope API Key（仅主播语音转写需要）

## 安装

```bash
cargo build --release --manifest-path server/Cargo.toml
copy .env.example .env
```

按需在 `.env` 填入密钥：

| 变量 | 用途 |
|---|---|
| `DEEPSEEK_API_KEY` | AI 问答，向 `platform.deepseek.com` 申请 |
| `AI_PROVIDER` | 文本问答提供方，默认 `deepseek` |
| `DASHSCOPE_API_KEY` | 主播语音转写，向 `bailian.console.aliyun.com` 申请 |
| `DASHSCOPE_ASR_MODEL` | 转写模型，默认 `qwen3-asr-flash` |
| `DASHSCOPE_ASR_LANGUAGE` | 转写语言，默认 `zh` |

测试依赖可选安装：

```bash
python -m pip install -r requirements-dev.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

## 启动与使用

```bash
cargo run --release --manifest-path server/Cargo.toml -- serve --port 8765
```

打开 `http://127.0.0.1:8765`：

1. 在输入框粘贴直播间地址（`https://live.douyin.com/<房间号>`），点“开始监听”。
2. 会弹出一个 Edge 窗口打开该直播间。必须使用有头模式：实测无头模式下抖音不渲染弹幕，见 `spec/002`。
3. 未登录即可采集观众评论；如需持久化登录状态，可在该窗口扫码登录一次，登录数据保存在 `browser_data/`。
4. 页面实时滚动展示评论，随时在底部对话框向 AI 提问。

## 常用命令

```bash
# 启动服务
cargo run --release --manifest-path server/Cargo.toml -- serve --port 8765

# 本地查询评论
cargo run --release --manifest-path server/Cargo.toml -- query --q 价格 --json

# 黄金集评测
cargo run --release --manifest-path server/Cargo.toml -- eval

# Rust 测试
cargo test --manifest-path server/Cargo.toml

# 契约测试与规格工具测试
python -m pytest -q

# 规格索引校验
python scripts/spec_sync.py --check
```

## 规格驱动开发

所有需求与设计以规格文档形式沉淀：

- 规格位于 `spec/planned|developing|implemented|discarded/NNN-slug.md`，所在目录即状态，改状态就移动文件。
- 规格与同编号、同 slug 的计划 `NNN-slug.plan.md` 放在同一目录。
- `spec/README.md` 是进度索引，由 `python scripts/spec_sync.py --write` 生成，禁止手工编辑。
- 提交前运行 `python scripts/spec_sync.py --check`，保证索引与目录一致。

完整规范、修改边界、重构流程与提交前检查清单见 `AGENTS.md`。

## AI 协作工作流（辅助）

项目使用 TRAE 维护规格、测试与实现，AI 协作部分分为两层：

- `.trae/`：项目实际加载的规则与技能。`rules/project_rules.md` 与 `skills/spec-tdd-workflow/` 为项目自有；`rules/common/`、`rules/python/` 与 `skills/{context-budget,security-review,tdd-workflow,verification-loop}` 派生自 ECC，未做修改。
- `tools/ecc/`：ECC（Everything Claude Code）2.2.3 的精简快照，提供规划、评审、TDD 等代理与技能的参考实现。裁剪了图片、多语言文档、测试与多编辑器适配目录，保留 `agents/`、`skills/`、`commands/`、`rules/`、`hooks/`、`scripts/` 等插件本体。

使用方式与上游地址见 [tools/ecc/README.md](tools/ecc/README.md)。不需要 AI 协作时，删除 `.trae/` 与 `tools/ecc/` 不影响应用运行。

## 数据与隐私

| 内容 | 位置 |
|---|---|
| 评论记录 | `data/comments.jsonl` |
| 本地查询索引 | `data/search.db` |
| 主播转写文本 | `data/transcripts.jsonl` |
| 行动状态 | `data/actions.db` |
| 报告与诊断快照 | `data/reports/`、`data/diagnostics/` |
| 浏览器登录态 | `browser_data/` |

- 音频分片只在内存与 ASR 请求体中出现，不写入本地。
- `.env`、`data/`、`browser_data/` 均被 `.gitignore` 排除，不进入仓库。
- `course_materials/` 内是合成评论与评估资料，不含真实采集数据。
- 日志与报告中不得出现密钥或完整数据库内容。

## 合规声明

本项目仅供学习与研究，请遵守抖音用户协议及相关法律法规，勿用于商业抓取或任何侵犯他人权益的用途。应用不会向直播间发送回复，采集数据只保存在本地。

## 许可证

本项目基于 [MIT License](LICENSE) 开源。

`tools/ecc/` 与 `.trae/` 中派生的部分来自 ECC，同样采用 MIT 许可，版权归原作者所有。第三方组件、版本与出处见 [NOTICE.md](NOTICE.md)。
