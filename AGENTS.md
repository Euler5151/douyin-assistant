# AGENTS.md：项目维护与协作规范

本文件面向所有后续会话与编码 Agent。开始任何需求、实现或验证前，先阅读本文件与 `spec/README.md`，再阅读相关规格和计划。

## 1. 项目概况

`douyin_assistant` 是本地运行的抖音直播评论与主播语音助手：

- 实时采集直播间评论，WebSocket 推送并落盘。
- 基于评论记录做 AI 问答与来源证据链。
- 规则洞察、行动队列、Markdown/HTML/CSV 报告。
- 本地评论查询索引、查询 API 与 CLI。
- 桌面端主播语音转写：页面音频捕获 + DashScope `qwen3-asr-flash`。
- 合成黄金集评测：意图识别与证据检索指标。

技术栈：FastAPI、Playwright（Microsoft Edge）、SQLite、原生 HTML/CSS/JS、pytest。

## 2. 规格与进度同步（强制）

### 2.1 状态即目录

- 规格与计划只能放在以下四个目录之一，所在目录就是它的状态：

| 目录 | 状态 | 含义 |
| --- | --- | --- |
| `spec/planned/` | `planned` | 已规划，尚未开始 |
| `spec/developing/` | `developing` | 正在开发 |
| `spec/implemented/` | `implemented` | 已完成并通过必要验证 |
| `spec/discarded/` | `discarded` | 已废弃，不再维护 |

- 状态词只允许 planned、developing、implemented、discarded，并且只由目录表示；文件内不再写状态行。
- 规格文件：`spec/<状态>/NNN-slug.md`
- 实施计划：`spec/<状态>/NNN-slug.plan.md`，与规格同编号、同 slug、同目录。
- 进度索引：`spec/README.md`（自动生成，禁止手工编辑表格）
- 同步工具：`scripts/spec_sync.py`
- 历史规格 001、002 没有独立计划，保留现状；从 003 起每个规格必须有对应计划。
- 状态目录可以为空：某个状态暂时没有规格时，对应目录为空或不建都正常；Git 不跟踪空目录，全新克隆后 `planned/`、`developing/`、`discarded/` 可能不存在，首次往该状态放文件时新建目录即可。`spec_sync.py` 不要求四个目录同时存在，只校验实际存在的目录名合法。
- `spec/plans/` 已废弃，不得再新建文件；`spec/` 根目录除 `README.md` 外不得放其他文件。

### 2.2 状态流转

1. 新需求：在 `spec/planned/` 新增规格与计划。
2. 开始实施：把规格与计划两个文件移动到 `spec/developing/`。
3. 完成且验证：移动到 `spec/implemented/`，勾选计划任务并记录验证证据。
4. 放弃：移动到 `spec/discarded/`，写明原因与已产生的影响。
5. 受阻：保留在 `spec/developing/`，在计划中写明阻塞条件；不得提前移动到 `implemented/`。

移动文件即改状态，不要只在正文写状态或复制文件；仓库纳入 Git 时使用 `git mv` 保留历史。

### 2.3 计划任务

- 计划使用 `- [ ]` / `- [x]` 表示可验证任务。
- 每完成一项就立即勾选，不要等全部结束再补。
- 未执行的验证项保持未勾选，并在旁边写明“未验证 / 待真实环境验证”。
- 任务应描述可观察结果，不写“优化代码”这类无法判断完成的目标。

### 2.4 索引生成与校验

修改规格、计划或状态后：

```bash
python scripts/spec_sync.py --write   # 重新生成 spec/README.md
python scripts/spec_sync.py --check   # 提交前校验
```

`--check` 会检查：

- 是否存在非法状态目录，或 `spec/` 根目录散落的规格文件。
- 是否残留废弃的 `spec/plans/` 目录。
- 规格编号是否重复。
- 计划是否有对应规格、slug 是否一致、是否与规格位于同一状态目录。
- 新规格是否缺少计划，或同一规格存在多个计划。
- 状态目录内是否有无法识别的文件。
- `spec/README.md` 是否与当前目录内容同步。

校验失败时先修正，不得跳过或手工改索引表格。

### 2.5 进度查询

当前开发进度只看 `spec/README.md`，不要在 AGENTS.md、README 或其他文档复制进度表，避免多处过期。

## 3. 开发规范

### 3.1 规格、用例与实现

- 按“规格 -> 用例 -> 实现 -> 效果核对”推进。
- 整理规格、用例或按 TDD 实现时，读取 `.trae/skills/spec-tdd-workflow/SKILL.md`。
- 实现前先写测试并运行到失败，再补最小实现，最后整理代码并回归。
- 不得通过删除断言、跳过用例或迎合错误输出获取通过。
- AI 功能分别核对程序逻辑、真实模型效果和页面操作；未执行的部分明确标为未验证。

### 3.2 修改边界

- 只修改当前规格范围内的功能，不顺手重构无关模块。
- 修改函数前先读懂原有实现，在原逻辑上调整，保留仍然正确的分支。
- 保持现有 API、UI id、测试契约；如需变更，先更新规格与测试。
- 不添加没有依据的兜底逻辑；失败按规格暴露并说明。

### 3.3 代码风格

- 注释使用中文，文件统一 UTF-8；生成后检查中文是否乱码。
- 代码与文档不使用 emoji。
- 前端不引入框架、构建步骤或外部 CDN。
- 新增依赖写入 `requirements.txt` 或 `requirements-dev.txt`。

### 3.4 运行环境

- Windows + PowerShell 5，命令需兼容 PowerShell 语法。
- 需要安装 Python 包时使用清华镜像：
  `python -m pip install <包名> -i https://pypi.tuna.tsinghua.edu.cn/simple`
- 启动应用：`python run.py --port 8766`
- 运行测试：`python -m pytest -q`
- 本地查询：`python -m app.cli query --q 价格 --json`
- 黄金集评测：`python -m app.cli eval`

### 3.5 模型与外部服务

- 不使用本地模型推理；AI 与语音识别只调用云端 API。
- 文本问答使用 DeepSeek；主播语音转写使用 DashScope `qwen3-asr-flash`。
- 密钥只放在 `.env` 或环境变量；不得在对话、代码、日志或报告中输出密钥值。
- 未经规格确认，不新增其他模型提供商或上传完整评论库。

### 3.6 测试目录组织

- 测试按主题/模块放在 `tests/` 子目录中，当前分组：
  - `tests/api/`：HTTP 接口与 WebSocket。
  - `tests/collector/`：采集器与选择器夹具。
  - `tests/core/`：配置、模型、存储、转写、查询、连接管理。
  - `tests/ai/`：AI 提供商、证据检索、规则洞察。
  - `tests/reporting/`：报告与行动队列。
  - `tests/frontend/`：前端静态契约。
  - `tests/tooling/`：CLI、评测、规格同步工具。
- 共享设施留在 `tests/` 根目录：`conftest.py`、`utils.py`、`fixtures/`，子目录通过 `from tests.utils import ...` 复用。
- 新增模块的测试放入最贴近的主题目录；新建子目录时同时添加空 `__init__.py`，保持 `tests` 包导入可用。
- 测试文件名沿用 `test_*.py`；不把测试散落回 `tests/` 根目录。

### 3.7 重构：特征测试先行

适用于需要重写、拆分或替换既有实现的模块；普通小改动不走这条流程。

1. 盘点关键功能：列出目标代码的对外入口、输入输出、副作用与错误分支，形成行为清单，目标是保留全量关键功能，不遗漏隐式行为。
2. 写特征测试：不修改被测代码，只断言当前真实行为，覆盖正常路径、边界、错误与副作用；测试放入对应主题目录。
3. 确认锁定：特征测试先全部通过，作为重构基线；现状里的可疑行为先记录，不在这一阶段修改。
4. 新建规格：按规格流程新增编号规格与计划，写清重构范围、必须保留的行为与验收标准。
5. TDD 重写：以特征测试为依据逐步替换实现，每一步都保持特征测试与全量回归通过；行为变化必须由规格说明并同步更新测试。
6. 小步提交：每个可验证步骤单独提交，提交信息注明规格编号。

约束：特征测试锁定的是现状而不是理想状态；发现 bug 时先新增规格修复，不在重构中顺手改行为；不删除断言、不跳过用例、不为让测试通过而迎合错误输出。

## 4. 数据、隐私与本地文件

- 评论：`data/comments.jsonl`
- 本地查询索引：`data/search.db`
- 主播转写文本：`data/transcripts.jsonl`
- 行动状态：`data/actions.db`
- 报告与导出：`data/reports/`
- 诊断快照：`data/diagnostics/`
- 浏览器登录态：`browser_data/`

约束：

- 音频分片只在内存与 ASR 请求体中出现，不写入本地。
- 诊断快照与报告只保存在本机。
- `.env`、`browser_data/`、`data/` 不提交 git。
- 日志与报告中不得出现密钥或完整数据库内容。

## 5. 真实环境验证

- 真实直播间验证使用配置中的测试房间；浏览器不强制静音，直播间声音可听（见规格 009）。
- 记录验证时间、房间地址、采集条数、转写段数与关键状态。
- 没有真实执行的内容标为“未验证”，不得用合成数据冒充真实采集。
- 页面验证至少检查：关键状态、核心操作、控制台错误与移动端/桌面端约定范围。

## 6. 提交前检查清单

- [ ] `python -m pytest -q` 全部通过。
- [ ] `python scripts/spec_sync.py --check` 通过。
- [ ] 相关规格与计划位于正确的状态目录，任务勾选与实际一致。
- [ ] 验证证据已写入规格或计划；未验证项已标注。
- [ ] 没有泄露密钥、登录态或未脱敏个人信息。
- [ ] 没有新增未使用的文件、依赖或调试输出。

## 7. 当前架构入口

```text
app/
├── main.py              # FastAPI 应用装配与生命周期
├── api/                 # REST 与 WebSocket 路由（按领域拆分）
│   ├── monitoring.py    # 监听、状态、健康、登录、诊断
│   ├── transcript_routes.py
│   ├── comments.py      # 评论、本地查询、规则洞察
│   ├── actions.py       # 行动队列
│   ├── reports.py       # 报告、导出、下载
│   ├── ask.py           # AI 问答 SSE
│   └── ws.py            # WebSocket 实时推送
├── api_utils.py         # 采集回调与路由辅助
├── connection.py        # WebSocket 连接管理
├── config.py            # 配置、选择器、路径、模型参数
├── models.py            # Pydantic 数据契约
├── collector.py         # Playwright 评论与主播音频采集
├── collector_scripts.py # 页面注入脚本与 Edge 启动参数
├── storage.py           # 评论 JSONL 存储
├── jsonl.py             # JSONL 历史读取（评论/转写共用）
├── transcript.py        # 主播语音转写服务与存储
├── evidence.py          # 证据检索：分词、来源筛选、片段
├── ai_service.py        # AI 提供商抽象与 DeepSeek 问答
├── insights.py          # 规则洞察
├── actions.py           # SQLite 行动队列
├── report.py            # 报告数据汇总与报告服务
├── report_common.py     # 报告公共结构与分组
├── report_markdown.py   # Markdown 渲染
├── report_html.py       # HTML 渲染
├── report_csv.py        # CSV 导出
├── query.py             # 本地评论索引与查询
├── evaluation.py        # 黄金集评测
├── cli.py               # 本地查询与评测 CLI
└── static/index.html
spec/                # 规格与计划：planned/ developing/ implemented/ discarded/
scripts/spec_sync.py # 规格目录与进度索引同步工具
tests/               # pytest 测试
```

## 8. 冲突处理

- 用户的最新明确指令优先于本文件与历史规格。
- 规格、计划与代码出现冲突时，先停止实现并说明冲突，不自行选择一方。
- 历史规格的正文不覆盖；如需变更，新增编号规格，并同步更新计划与索引。

## 9. 版本管理

- 仓库使用 Git 维护，主分支为 `main`，提交信息采用 `<type>: <description>`，type 取 feat、fix、refactor、docs、test、chore、perf、ci。
- 每次变更在通过 `python -m pytest -q` 与 `python scripts/spec_sync.py --check` 后提交，保证每个提交都可用、可回溯。
- 一个提交只做一件事；涉及规格时在提交信息里带上编号，便于对照（如 `feat: hide sample comments (spec 010)`）。
- 不提交 `.env`、`data/`、`browser_data/`、缓存与日志，由 `.gitignore` 保证；提交前用 `git status` 确认没有密钥、登录态或采集数据。
- 已配置 `origin`（GitHub 私有仓库），通过验证的提交推送到 `origin/main`，保持远端与本地一致。
- 不强制推送、不改写既有历史；需要回退时新增提交说明原因。
