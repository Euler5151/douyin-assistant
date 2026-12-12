# 规格与开发进度

> 本文件由 `python scripts/spec_sync.py --write` 生成，请勿手工编辑表格。
> 状态即目录：文件所在目录决定状态，改状态就移动文件。
> 提交前运行 `python scripts/spec_sync.py --check`；详细规范见 `AGENTS.md`。

## 状态说明

| 目录 | 状态 | 含义 |
| --- | --- | --- |
| spec/planned/ | planned | 已规划，尚未开始 |
| spec/developing/ | developing | 正在开发 |
| spec/implemented/ | implemented | 已完成并通过必要验证 |
| spec/discarded/ | discarded | 已废弃，不再维护 |

## 规格索引

| 编号 | 规格 | 状态 | 计划 | 任务进度 |
| --- | --- | --- | --- | --- |
| 001 | [Spec 001：抖音直播间评论助手（Live Comment Assistant）](implemented/001-live-comment-assistant.md) | implemented | 无（历史规格） | - |
| 002 | [Spec 002：弹幕区 DOM 选择器实测校准](implemented/002-dom-selector-calibration.md) | implemented | 无（历史规格） | - |
| 003 | [Spec 003：界面视觉与交互优化](implemented/003-ui-redesign.md) | implemented | [计划](implemented/003-ui-redesign.plan.md) | 23/23 |
| 004 | [Spec 004：直播观众情报与行动台](implemented/004-live-audience-intelligence.md) | implemented | [计划](implemented/004-live-audience-intelligence.plan.md) | 24/24 |
| 005 | [Spec 005：主播语音转写](implemented/005-streamer-speech-transcript.md) | implemented | [计划](implemented/005-streamer-speech-transcript.plan.md) | 23/23 |
| 006 | [Spec 006：代码审查修复（第一批）](implemented/006-review-hardening-batch1.md) | implemented | [计划](implemented/006-review-hardening-batch1.plan.md) | 7/7 |
| 007 | [Spec 007：代码审查修复（第二批：性能与提示安全）](implemented/007-review-hardening-batch2.md) | implemented | [计划](implemented/007-review-hardening-batch2.plan.md) | 9/9 |
| 008 | [Spec 008：代码审查修复（第三批：LOW 项收尾）](implemented/008-review-hardening-batch3.md) | implemented | [计划](implemented/008-review-hardening-batch3.plan.md) | 10/10 |
| 009 | [Spec 009：采集器取消强制静音](implemented/009-collector-unmuted-audio.md) | implemented | [计划](implemented/009-collector-unmuted-audio.plan.md) | 4/5 |
| 010 | [Spec 010：页面隐藏示例评论](implemented/010-hide-sample-comments.md) | implemented | [计划](implemented/010-hide-sample-comments.plan.md) | 5/6 |
| 011 | [Spec 011：规格状态目录化管理](implemented/011-spec-state-directories.md) | implemented | [计划](implemented/011-spec-state-directories.plan.md) | 6/6 |
| 012 | [Spec 012：测试目录按主题分组](implemented/012-tests-by-theme.md) | implemented | [计划](implemented/012-tests-by-theme.plan.md) | 6/6 |
| 013 | [Spec 013：页面横竖屏自适应](implemented/013-orientation-layout.md) | implemented | [计划](implemented/013-orientation-layout.plan.md) | 4/5 |
| 014 | [Spec 014：后端特征测试基线](implemented/014-backend-characterization-tests.md) | implemented | [计划](implemented/014-backend-characterization-tests.plan.md) | 7/7 |
| 015 | [Spec 015：修复 ask_stream 历史对话契约问题](implemented/015-ai-history-contract.md) | implemented | [计划](implemented/015-ai-history-contract.plan.md) | 3/3 |
| 016 | [Spec 016：后端特征测试补充：采集器浏览器初始化](implemented/016-collector-browser-characterization.md) | implemented | [计划](implemented/016-collector-browser-characterization.plan.md) | 3/3 |
| 017 | [Spec 017：后端全量模块重构](implemented/017-backend-module-refactor.md) | implemented | [计划](implemented/017-backend-module-refactor.plan.md) | 7/7 |
| 018 | [Spec 018：Rust 后端迁移总纲](implemented/018-rust-backend-migration.md) | implemented | [计划](implemented/018-rust-backend-migration.plan.md) | 9/9 |
| 019 | [Spec 019：Rust 迁移的契约测试与黄金夹具](implemented/019-rust-contract-baseline.md) | implemented | [计划](implemented/019-rust-contract-baseline.plan.md) | 8/8 |
| 020 | [Spec 020：Rust 数据核心（存储、查询、CLI 与评测）](implemented/020-rust-data-core.md) | implemented | [计划](implemented/020-rust-data-core.plan.md) | 9/9 |
| 021 | [Spec 021：Rust 洞察、行动队列与报告](implemented/021-rust-insights-actions-reports.md) | implemented | [计划](implemented/021-rust-insights-actions-reports.plan.md) | 8/8 |
| 022 | [Spec 022：Rust HTTP/WebSocket 服务层](implemented/022-rust-http-ws-service.md) | implemented | [计划](implemented/022-rust-http-ws-service.plan.md) | 8/8 |
| 023 | [Spec 023：Rust AI 问答与主播语音转写](implemented/023-rust-ai-and-transcript.md) | implemented | [计划](implemented/023-rust-ai-and-transcript.plan.md) | 8/8 |
| 024 | [Spec 024：Rust 浏览器采集器（CDP）](implemented/024-rust-cdp-collector.md) | implemented | [计划](implemented/024-rust-cdp-collector.plan.md) | 8/9 |
| 025 | [Spec 025：并行切换与最终验收](implemented/025-rust-cutover.md) | implemented | [计划](implemented/025-rust-cutover.plan.md) | 6/6 |
| 026 | [Spec 026：重构后的项目结构与演进规划](implemented/026-project-structure.md) | implemented | [计划](implemented/026-project-structure.plan.md) | 6/6 |
| 027 | [Spec 027：前端资源独立（P2）](implemented/027-frontend-resource-independence.md) | implemented | [计划](implemented/027-frontend-resource-independence.plan.md) | 8/8 |
| 028 | [Spec 028：Python 参考实现归档退役（P3）](implemented/028-python-reference-retirement.md) | implemented | [计划](implemented/028-python-reference-retirement.plan.md) | 8/8 |

## 未完成计划

- spec/implemented/009-collector-unmuted-audio.md：剩余 1 项
- spec/implemented/010-hide-sample-comments.md：剩余 1 项
- spec/implemented/013-orientation-layout.md：剩余 1 项
- spec/implemented/024-rust-cdp-collector.md：剩余 1 项

## 维护流程

1. 新需求：在 `spec/planned/` 新增 `NNN-slug.md` 与 `NNN-slug.plan.md`，写清目标、非目标与验收标准。
2. 开始实施：把两个文件移动到 `spec/developing/`。
3. 开发中：每完成一项就勾选计划中的 `- [x]`；未验证项保持未勾选并注明原因。
4. 完成并验证：把两个文件移动到 `spec/implemented/`。
5. 放弃：把两个文件移动到 `spec/discarded/`，写明原因与已产生的影响。
6. 状态变更后运行 `--write` 重新生成索引，提交前运行 `--check`。
