# Spec 026：重构后的项目结构与演进规划

## 背景

Spec 018-025 已完成 Rust 后端迁移。随后按本规格执行 P1：把接近维护上限的 `api/mod.rs` 与 `collector/cdp.rs` 按职责拆分。P2、P3 仍为可选演进项，未执行。

拆分前基线：

| 文件 | 行数 |
| --- | ---: |
| `server/src/api/mod.rs` | 749 |
| `server/src/collector/cdp.rs` | 709 |

## 目标

1. 明确 Rust 后端的目录结构、分层依赖与模块职责。
2. 明确 Python 参考实现、契约测试、黄金夹具与迁移工具的定位和生命周期。
3. 完成 P1 文件拆分：`api/` 与 `collector/` 按领域拆成子模块，行为契约不变。
4. 为 P2、P3 等需要修改或删除原文件的可选步骤设定授权前置条件。

## 当前结构

```text
douyin_assistant/
├── server/                          # Rust 后端（生产入口）
│   ├── Cargo.toml
│   ├── Cargo.lock
│   ├── .gitignore                   # 忽略 target/
│   ├── src/
│   │   ├── main.rs                  # 进程入口
│   │   ├── lib.rs                   # 模块导出
│   │   ├── cli.rs                   # serve / query / insights / eval
│   │   ├── server.rs                # Axum 装配、静态前端、退出
│   │   ├── state.rs                 # 共享状态、启动恢复、评论回调
│   │   ├── api/
│   │   │   ├── mod.rs               # 路由表与共享校验
│   │   │   ├── monitoring.rs        # start/stop/status/health/login/diagnostics
│   │   │   ├── comments.rs          # comments/query/insights
│   │   │   ├── actions.rs
│   │   │   ├── reports.rs
│   │   │   ├── ask.rs
│   │   │   ├── transcript.rs
│   │   │   └── ws.rs
│   │   ├── collector/
│   │   │   ├── mod.rs               # CollectorControl 接口
│   │   │   ├── cdp.rs               # 生命周期、启动与停止
│   │   │   ├── browser.rs           # Edge 发现、浏览器启动、遮罩
│   │   │   ├── comments.rs          # 容器等待、绑定事件、去重、批处理
│   │   │   ├── health.rs            # 健康状态与诊断快照
│   │   │   ├── audio.rs             # 音频启动与停止
│   │   │   ├── scripts.rs           # 页面脚本
│   │   │   └── fake.rs              # 测试替身
│   │   ├── config.rs
│   │   ├── models.rs
│   │   ├── jsonl.rs
│   │   ├── storage.rs
│   │   ├── query.rs
│   │   ├── insights.rs
│   │   ├── evidence.rs
│   │   ├── actions.rs
│   │   ├── report*.rs
│   │   ├── evaluation.rs
│   │   ├── ai.rs
│   │   ├── asr.rs
│   │   ├── transcript.rs
│   │   ├── connection.rs
│   │   └── util.rs
│   └── tests/                       # 黄金、CLI、服务、转写、数据边界
├── app/                             # Python 原实现（保留，不修改）
│   └── static/index.html            # 前端单页，Rust 只读服务
├── tests/
│   ├── contract/                    # 双后端契约测试（61 条）
│   └── api/ core/ collector/ ...    # 既有 Python 特征测试（385 条）
├── spec/                            # 规格与计划
├── scripts/
│   ├── spec_sync.py
│   └── generate_golden.py
├── data/                            # 运行时数据，不提交
├── browser_data/                    # Edge 登录态，不提交
├── .env
├── AGENTS.md                        # 原文件，按用户要求未修改
└── README.md                        # 原文件，按用户要求未修改
```

## P1 落地结果

| 文件 | 行数 |
| --- | ---: |
| `api/mod.rs` | 157 |
| `api/monitoring.rs` | 137 |
| `api/comments.rs` | 108 |
| `api/actions.rs` | 115 |
| `api/reports.rs` | 107 |
| `api/ask.rs` | 130 |
| `api/transcript.rs` | 38 |
| `api/ws.rs` | 49 |
| `collector/cdp.rs` | 285（含单元测试） |
| `collector/browser.rs` | 152 |
| `collector/comments.rs` | 144 |
| `collector/health.rs` | 162 |
| `collector/audio.rs` | 71 |
| `collector/scripts.rs` | 261 |
| `collector/fake.rs` | 219 |

拆分后所有文件均低于 400 行维护目标。

## 分层与依赖

```text
main / cli
    │
    ▼
server（装配）──► state（共享状态、服务编排）
    │                    │
    ▼                    ├──► domain：insights / evidence / report* / evaluation
api（HTTP/WS/SSE）        │
    │                    └──► infra：storage / query / actions / transcript
    │                                   ai / asr / collector
    ▼
connection / axum
```

约束：

1. `api` 只做协议转换、参数校验与错误文案，不写业务规则。
2. `domain` 只依赖 `models`、`config`、`util`，不依赖 `api`、`state`、外部客户端。
3. `infra` 负责持久化、外部服务与浏览器，不反向依赖 `api`。
4. `state` 是组合根，负责构造并注入 domain 与 infra 服务。
5. `collector` 通过 `CollectorControl` 接口暴露能力；服务层只依赖接口，`fake.rs` 是同接口测试替身。
6. `config`、`models`、`util` 是叶子模块，不允许依赖其他业务模块。

## 模块职责

| 层 | 模块 | 职责 |
| --- | --- | --- |
| 入口 | `main.rs`、`cli.rs` | 日志、命令解析、退出码、serve/query/insights/eval |
| 装配 | `server.rs`、`state.rs` | Axum、静态文件、生命周期、共享状态、评论批次回调 |
| 传输 | `api/mod.rs` 与子模块、`connection.rs` | REST、SSE、WebSocket、连接广播、请求校验 |
| 领域 | `insights.rs`、`evidence.rs`、`report*.rs`、`evaluation.rs` | 规则洞察、证据检索、报告渲染、评测指标 |
| 数据 | `storage.rs`、`jsonl.rs`、`query.rs`、`actions.rs`、`transcript.rs` | 评论/行动/转写持久化、SQLite 查询 |
| 外部 | `ai.rs`、`asr.rs`、`collector/*` | DeepSeek、DashScope、Edge/CDP |
| 契约 | `config.rs`、`models.rs`、`util.rs` | 配置、数据模型、时间/哈希/转义 |

## 测试与数据边界

| 目录 | 定位 | 运行方式 |
| --- | --- | --- |
| `tests/contract/` | Python/Rust 共同行为契约，黑盒 HTTP/WS/SSE | `python -m pytest tests/contract -q`；`CONTRACT_BACKEND=python` 回归基线 |
| `server/tests/` | Rust 原生集成测试：黄金夹具、CLI、服务流程、转写 | `cargo test --manifest-path server/Cargo.toml` |
| `server/src/**` | Rust 单元测试 | 随 `cargo test` 执行 |
| `tests/api|core|collector|...` | 原有 Python 特征测试，锁定旧实现 | `python -m pytest -q` |
| `server/tests/golden/` | Python 现状生成的黄金输出 | 由 Rust 测试逐字比对 |

规则：

1. 新功能先写契约测试，再写实现；契约测试必须能在 Python 与 Rust 之间切换。
2. 领域规则变化先更新黄金夹具，并由规格说明行为变化。
3. CLI 输出变化同时影响 `cli_contract` 与黄金夹具。
4. 既有 Python 测试只作为参考基线，不要求覆盖 Rust 内部实现。
5. 运行数据统一放在 `<base-dir>/data/`，浏览器登录态放在 `<base-dir>/browser_data/`；契约测试使用临时工作区，不读写真实数据。

## 后续演进（不在本规格内执行）

### P2：前端资源独立

将 `app/static/index.html` 移到 `web/index.html`，Rust 静态目录改为 `web/`。需要新增规格、同步 Python 与 Rust 的静态路径，并得到用户明确授权。

### P3：Python 参考实现退役

在 Rust 长期稳定、真实直播间验证通过后，归档或删除 Python `app/` 与旧测试，保留或迁移 `app/static`，并删除 `scripts/generate_golden.py` 生成链。需要用户明确授权与独立退役规格。

### P4：发布与部署

```powershell
cargo build --release --manifest-path server/Cargo.toml
cargo install --path server
douyin-assistant serve --port 8766
python -m pytest tests/contract -q
python scripts/spec_sync.py --check
```

安装后的二进制默认以当前工作目录作为基准目录；可用全局参数 `--base-dir` 指定项目目录。

## 非目标

- P1 不改变任何 HTTP 路径、字段、状态码、错误文案、WebSocket 消息与 SSE 事件序列。
- P1 不改变采集器去重、时间戳、200 毫秒批处理、健康字段与音频分片语义。
- 不删除 Python 原实现，不修改 `AGENTS.md` 与 `README.md`。
- 不执行 P2、P3。

## 验收标准

- P1 拆分完成，所有拆分文件低于 400 行。
- 61 条契约测试对 Python 与 Rust 均通过；29 条 Rust 测试通过。
- `cargo check --all-targets` 无警告，`cargo build --release` 成功。
- `python scripts/spec_sync.py --check` 通过。
- P2、P3 在获得明确授权并新增相应规格前不得执行。

## 未验证项

- P1 拆分后的长期可维护性需后续迭代评估。
- P2 前端路径迁移与 P3 Python 退役尚未开始，未验证。
- 真实直播间、真实 DeepSeek 与 DashScope 调用沿用 Spec 023、024 的未验证状态。
