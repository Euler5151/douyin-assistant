# Spec 011 实施计划：规格状态目录化管理

- [x] 重写 spec_sync.py：按四状态目录扫描，校验目录、编号、slug、计划配对与遗留 plans 目录
- [x] 重写测试并先红后绿（13 条先失败，实现后通过）
- [x] 迁移 001–010 到 implemented/，计划改名为 .plan.md，状态行转备注
- [x] 生成索引并通过 spec_sync --check
- [x] 更新 AGENTS.md 与 .trae/rules/project_rules.md 固化目录化规范
- [x] 全量回归通过（278 passed）
