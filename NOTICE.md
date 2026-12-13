# 第三方组件声明

本项目主体采用 MIT 许可，版权归 `Euler5151` 所有，全文见 [LICENSE](LICENSE)。

下列第三方内容随仓库分发，其版权与许可条件如下。完整的许可原文保存在对应目录内，分发或再发布时请一并保留。

## ECC（Everything Claude Code）

| 项目 | 内容 |
|---|---|
| 版本 | 2.2.3（`ecc-universal`） |
| 上游 | https://github.com/affaan-m/ECC |
| 许可 | MIT License |
| 版权 | Copyright (c) 2026 Affaan Mustafa |
| 仓库内位置 | `tools/ecc/` |
| 许可原文 | `tools/ecc/LICENSE` |

`tools/ecc/` 为上游精简快照，保留了 `agents/`、`skills/`、`commands/`、`rules/`、`hooks/`、`scripts/`、`config/`、`contexts/`、`mcp-configs/`、`schemas/`、`workflows/`、`plugins/`、`.claude-plugin/`、英文文档与根目录清单文件；裁剪了图片资源、多语言翻译文档、上游测试与多编辑器适配目录。文件内容未做修改。

## `.trae/` 中的派生内容

以下文件与 ECC 2.2.3 中的同名文件内容一致，属于原样引用：

- `.trae/rules/common/` 下全部文件
- `.trae/rules/python/` 下全部文件
- `.trae/skills/context-budget/`
- `.trae/skills/security-review/`
- `.trae/skills/tdd-workflow/`
- `.trae/skills/verification-loop/`

上述内容的版权归 ECC 作者所有，按 MIT 许可分发，许可原文见 `tools/ecc/LICENSE`。

`.trae/rules/project_rules.md` 与 `.trae/skills/spec-tdd-workflow/` 为本项目自有内容。

## 运行时依赖

Rust 与 Python 依赖的许可信息由各自包管理器维护：

- Rust：`server/Cargo.lock`，各 crate 的许可见 crates.io 对应页面。
- Python：`requirements-dev.txt`，仅用于测试与规格同步工具。
