# ECC 辅助快照

本目录是 [ECC（Everything Claude Code）](https://github.com/affaan-m/ECC) 2.2.3 的精简快照，作为本项目的 AI 协作工作流参考，不参与应用运行。

## 来源与许可

| 项目 | 内容 |
|---|---|
| 版本 | 2.2.3（`ecc-universal`） |
| 上游 | https://github.com/affaan-m/ECC |
| 许可 | MIT License |
| 版权 | Copyright (c) 2026 Affaan Mustafa |
| 许可原文 | [LICENSE](LICENSE) |

## 保留与裁剪

保留插件本体：`agents/`（72 个代理）、`skills/`（328 个技能）、`commands/`（99 个命令）、`rules/`、`hooks/`、`scripts/`、`config/`、`contexts/`、`mcp-configs/`、`schemas/`、`workflows/`、`plugins/`、`.claude-plugin/`，以及英文文档与根目录清单文件。

裁剪内容与原因：

- `assets/`：图片资源，与本项目无关。
- `docs/` 下的多语言翻译目录（`ja-JP`、`zh-CN` 等）与 `drafts/`：保留英文文档即可，减小仓库体积。
- `tests/`、`ecc2/`、`pi/`、`docker/`：上游开发与发行流程，辅助使用不需要。
- `.kiro/`、`.cursor/`、`.opencode/` 等 20 多个编辑器适配目录：本项目在 TRAE 中使用，不逐一携带。

## 使用方式

本项目实际加载的规则与技能已经放在仓库根 `.trae/`，无需安装本目录即可工作：

- `.trae/rules/project_rules.md`：项目自有规则。
- `.trae/skills/spec-tdd-workflow/`：项目自有方法技能。
- `.trae/rules/common/`、`.trae/rules/python/`、`.trae/skills/{context-budget,security-review,tdd-workflow,verification-loop}`：与 ECC 同名文件一致，原样引用。

需要使用更完整的代理或技能时，从本目录复制到目标位置：

```bash
# 技能：复制到项目 .trae/skills/ 或用户级 TRAE 技能目录
# 代理：复制到 Claude Code 的用户代理目录（Windows 为 %USERPROFILE%\.claude\agents\）
```

上游支持插件方式安装与全量更新，涉及 `assets`、多语言文档与编辑器适配时，直接使用上游仓库或 `npx ecc-universal` 系列命令，不要在本快照上补文件。

## 升级

替换整个 `tools/ecc/` 目录，并同步更新仓库根 [NOTICE.md](../../NOTICE.md) 中的版本号。升级后如 `.trae/` 派生文件与新版不一致，按项目需要决定是否跟随更新。
