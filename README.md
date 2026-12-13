# 抖音直播间评论与主播语音助手

本地运行的抖音直播间观察工具：实时采集弹幕评论并在网页中展示，积累一段时间后可以基于评论记录向 AI 提问；同时支持主播语音转写、规则洞察、行动队列与报告导出。应用只读取直播间内容，不向直播间发送任何回复。

## 使用场景与边界

| 维度 | 本项目约定 |
|---|---|
| 场景 | 使用者在本地观察一个有观众评论的抖音直播间，围绕一段时间内的讨论提问 |
| 输入 | 直播间 Web 地址、采集到的评论记录、使用者的问题 |
| 功能 | 监听与停止、实时展示、历史回填、评论查询、AI 问答、洞察、行动、报告、语音转写 |
| 结果 | 基于评论记录得到可回看原文依据的回答，并可导出报告 |
| 限制 | 只支持抖音网页版直播；本地单人应用；不自动回复、不管理直播间、不检索站外资料、不声称拿到完整历史 |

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

## 数据流

```text
直播间页面 --CDP--> 采集器 --> 去重 / 采集时间 --> 内存 + JSONL --> WebSocket --> 页面评论流
                                                    |
                                                    +--> 查询索引 / 规则洞察 / 行动队列 / 报告导出

页面提问 --> /api/ask --> 证据检索 --> 组装评论上下文 --> DeepSeek 流式 --> SSE --> 回答与引用
```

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
tests/contract/          后端黑盒契约测试
tests/tooling/           规格同步工具测试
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

## 安装与配置

```bash
cargo build --release --manifest-path server/Cargo.toml
copy .env.example .env   # Windows PowerShell
cp .env.example .env     # macOS / Linux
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

所有需求与设计以规格文档形式沉淀，先写清预期，再实现与验证。

### 规格的三阶段作用

| 阶段 | 规格回答什么 | 要保留的信息 |
|---|---|---|
| 规划 | 诉求如何拆解 | 目标、场景、用户、范围、待确认问题、被否定的方向 |
| 开发 | 约束实现方向 | 功能约定、关键流程、边界、失败处理、验收标准 |
| 持续迭代 | 项目为什么是现在这样 | 已有功能、设计理由、变更记录、替代关系、已知限制 |

### 状态即目录

- 规格位于 `spec/planned|developing|implemented|discarded/NNN-slug.md`，所在目录即状态，改状态就移动文件。
- 规格与同编号、同 slug 的计划 `NNN-slug.plan.md` 放在同一目录；计划用可勾选任务表达可观察结果。
- `spec/README.md` 是进度索引，由 `python scripts/spec_sync.py --write` 生成，禁止手工编辑。
- 提交前运行 `python scripts/spec_sync.py --check`，保证索引与目录一致。
- 涉及接口、数据格式或迁移时，规格中单独写明“契约不变量”：路径、字段、状态码、消息序列、文件格式、前端行为中哪些不能变。

### 设计记录与实现记录

只读代码能知道系统怎样运行，读不出当初为什么这样选。新增或调整功能时，规格同时保留：

- 设计记录：为什么这样做、否定过哪些方案、这次变化服务哪个场景和用户。
- 实现记录：现在怎样工作、接口怎样连接、哪些功能已完成、当前状态是什么。

完整规范、修改边界、重构流程与提交前检查清单见 [AGENTS.md](AGENTS.md)。

## 验证与质量

### 小步 TDD

1. 红灯：先写测试并实际运行，确认目标行为导致断言失败；导入或环境错误不算有效红灯。
2. 绿灯：补最小实现，运行到通过。不删断言、不跳过用例、不迎合错误输出。
3. 整理：行为不变地改善组织，再跑相关测试与全量回归。

只改当前规格范围内的功能；发现缺陷另开规格修复，不在重构中顺手改行为；不添加没有依据的兜底逻辑。

### AI 功能的三层验证

| 层次 | 检查什么 | 方法 |
|---|---|---|
| 程序逻辑 | 字段结构、范围筛选、状态流转、SSE 事件序列 | 确定性断言；模型替身只用于制造指定返回、错误或超时 |
| 模型效果 | 事实、否定、条件、数量、诉求是否与原文一致 | 真实调用，对照原文和预先确定的评价标准 |
| 用户流程 | 输入、反馈、修改、最终保存是否顺畅 | 真实页面或真实客户端操作 |

三层分别报告，不用一层的通过替代另一层。测试与黄金夹具位置：Rust 在 `server/tests/`，黑盒契约在 `tests/contract/`，工具测试在 `tests/tooling/`。

### 当前未验证项

以下内容依赖真实环境，未纳入自动化通过声明：

- 真实直播间长时间采集的稳定性与页面结构变化。
- 真实 DeepSeek 问答与 DashScope 转写的效果与稳定性。
- 真实页面端到端操作与窄屏布局的人工验收。

## 基于 Test Case 的功能清单

清单从测试反推，用于重构前核对必须保留的能力、评审时逐条抽查、接手时快速阅读现有功能。测试存在不等于测试通过，执行结果单独报告。

| 编号 | 功能（主体 + 行为） | 主要测试 | 状态 |
|---|---|---|---|
| F01 | 监听控制：输入直播间地址开始监听，可停止，状态与健康信息可查 | `server/tests/service_flow.rs`、`tests/contract/test_status_health.py` | 已锁定 |
| F02 | 评论采集：CDP 打开直播间、捕获弹幕、批量回调、去重与容错 | `server/src/collector/cdp.rs`、`server/tests/service_flow.rs` | 已锁定 |
| F03 | 评论存储：内存加 JSONL 持久化，启动恢复，坏行跳过 | `server/tests/core_edges.rs` | 已锁定 |
| F04 | 评论查询：关键词、昵称、时间范围、意图、房间与分页 | `tests/contract/test_comments_query.py` | 已锁定 |
| F05 | 实时推送：WebSocket 连接即下发状态，多客户端接收 | `tests/contract/test_websocket.py`、`server/tests/service_flow.rs` | 已锁定 |
| F06 | AI 问答：SSE 事件序列、历史透传、证据不足时跳过模型、空评论提示 | `tests/contract/test_ask_sse.py` | 已锁定 |
| F07 | AI 上下文：按最近记录截断并提示省略范围 | `server/tests/core_edges.rs` | 已锁定 |
| F08 | 证据检索：回答引用的记录来自本次输入 | `server/tests/golden_parity.rs` | 已锁定 |
| F09 | 规则洞察：时间窗口、重复问题、分类计数、高频问题、行动状态 | `tests/contract/test_insights.py`、`server/tests/golden_parity.rs` | 已锁定 |
| F10 | 行动队列：评论与洞察转行动，状态流转，删除与缺失处理 | `tests/contract/test_actions.py`、`server/tests/core_edges.rs` | 已锁定 |
| F11 | 报告导出：Markdown、HTML、CSV，缺失文件与路径穿越处理 | `tests/contract/test_reports.py`、`server/tests/golden_parity.rs` | 已锁定 |
| F12 | 语音转写：需监听中才可启动，分段保存，限额，停止幂等，缺密钥提示 | `tests/contract/test_transcript.py`、`server/tests/transcript_flow.rs` | 已锁定 |
| F13 | 评测：黄金集输出一致，舍入与 Python 实现一致 | `server/tests/cli_contract.rs`、`server/tests/golden_parity.rs` | 已锁定 |
| F14 | CLI：查询、洞察、评测输出契约，非法参数退出码 | `server/tests/cli_contract.rs` | 已锁定 |
| F15 | 静态前端：首页与资源可访问，未知路径处理 | `tests/contract/test_static.py` | 已锁定 |
| F16 | 规格同步：状态目录、计划配对、索引生成与校验 | `tests/tooling/test_spec_sync.py` | 已锁定 |
| F17 | 真实环境链路：真实直播间采集、真实模型回答、页面端到端操作 | 人工与真实环境复核 | 未验证 |

维护规则：状态只取“已锁定（有通过的测试）、待补充（测试不足）、known-bad（旧缺陷已进入基线）、未验证（依赖真实环境）”四种；行为变化时同步更新清单与测试。

## AI 协作工作流（辅助）

项目使用 TRAE 维护规格、测试与实现，AI 协作部分分为两层：

- `.trae/`：项目实际加载的规则与技能。`rules/project_rules.md`、`skills/spec-tdd-workflow/` 与 `skills/project-delivery-playbook/` 为项目自有；`rules/common/`、`rules/python/` 与 `skills/{context-budget,security-review,tdd-workflow,verification-loop}` 派生自 ECC，未做修改。
- `tools/ecc/`：ECC（Everything Claude Code）2.2.3 的精简快照，提供规划、评审、TDD 等代理与技能的参考实现。裁剪了图片、多语言文档、测试与多编辑器适配目录，保留 `agents/`、`skills/`、`commands/`、`rules/`、`hooks/`、`scripts/` 等插件本体。

分工边界：Agent 负责读代码、改实现、跑测试、汇总证据；人负责确定目标、判断是否越界、验收与发布。规则写进 `AGENTS.md` 不等于自动执行，需要核对产物是否符合规则。

使用方式与上游地址见 [tools/ecc/README.md](tools/ecc/README.md)，项目级推进方法见 [project-delivery-playbook](.trae/skills/project-delivery-playbook/SKILL.md)。不需要 AI 协作时，删除 `.trae/` 与 `tools/ecc/` 不影响应用运行。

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

## 文档导航

| 文档 | 内容 |
|---|---|
| [AGENTS.md](AGENTS.md) | 项目维护规范、规格流程、修改边界、提交前检查清单 |
| [spec/README.md](spec/README.md) | 当前规格、状态与任务进度索引 |
| [project-delivery-playbook](.trae/skills/project-delivery-playbook/SKILL.md) | 项目级推进方法：规格、验证、重构迁移、AI 排障与评估、开源打包 |
| [spec-tdd-workflow](.trae/skills/spec-tdd-workflow/SKILL.md) | 单个需求内的规格整理、用例固化与 TDD 流程 |
| [tools/ecc/README.md](tools/ecc/README.md) | ECC 辅助快照的来源、版本与使用方式 |
| [NOTICE.md](NOTICE.md) | 第三方组件、版本、出处与许可 |
