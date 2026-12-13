# 项目规则

## 工作方式

- 本项目按“规格 -> 用例 -> 实现 -> 效果核对”推进。需求变化先在 `spec/` 新增编号文档（`NNN-slug.md`），历史规格保留，不覆盖旧版本。
- 整理规格、用例或按 TDD 实现时，读取 `.trae/skills/spec-tdd-workflow/SKILL.md`，按用户指定阶段执行，不因讨论需求就自动写代码。
- 涉及实现时先运行测试确认目标行为失败，再补最小实现，最后整理代码并回归相关测试；不通过删除断言、跳过用例或迎合错误输出获取通过。
- AI 功能分别核对程序逻辑、真实模型效果和页面操作；未执行的部分标为未验证，不编造运行日志或通过结论。
- 重构既有实现时按“特征测试先行”执行：先用测试锁定当前关键行为，再以 TDD 逐步替换实现；行为变化必须先有规格说明，详情见 `AGENTS.md` 第 3.7 节。

## 规格与进度同步

- 完整规范见项目根目录 `AGENTS.md` 的“规格与进度同步（强制）”章节；本文件只保留执行要点。
- 状态即目录：规格放 `spec/planned|developing|implemented|discarded/NNN-slug.md`，计划放同目录的 `NNN-slug.plan.md`；改状态就是移动文件，文件内不写状态行。
- 状态词只允许 `planned`、`developing`、`implemented`、`discarded`，由目录决定，不写错也无需同步两份状态。
- 开发中完成一项就勾选计划任务；未验证项保留为未勾选，在计划中注明原因。
- `spec/README.md` 是规格与进度索引，由 `python scripts/spec_sync.py --write` 生成；提交前运行 `python scripts/spec_sync.py --check`。
- 新增规格必须同时新增对应计划；历史规格 001、002 无独立计划，保留在 `spec/implemented/`。

## 代码约定

- 注释使用中文，文件统一 UTF-8 编码；生成或修改后检查中文是否乱码，发现乱码立即修正。
- 修改函数前先读懂原有实现，在原逻辑基础上调整，保留仍然正确的分支与行为。
- 不添加没有依据的兜底逻辑，失败行为按规格暴露并说明。
- 代码与文档中不使用 emoji。
- 测试按主题/模块放在 `tests/` 子目录（api、collector、core、ai、reporting、frontend、tooling）；`conftest.py`、`utils.py`、`fixtures/` 留在 `tests/` 根目录共享，新建子目录需补 `__init__.py`。

## 运行环境

- 当前为 Windows + PowerShell 5 环境，命令需兼容 PowerShell 语法。
- 启动应用：`cargo run --release --manifest-path server/Cargo.toml -- serve --port 8766`；运行测试：`python -m pytest -q`。
- 业务模型密钥放在 `.env`，不在对话、代码或日志中输出凭据值。

## 版本管理

- 每个变更在通过 `python -m pytest -q` 与 `python scripts/spec_sync.py --check` 后提交到 Git，提交信息用 `<type>: <description>`，涉及规格时带上编号。
- 通过验证的提交推送到 `origin/main`，保持远端与本地一致；不提交 `.env`、`data/`、`browser_data/` 与缓存；不强制推送、不改写既有历史。
