# Spec 012 实施计划：测试目录按主题分组

- [x] 建立 api/、collector/、core/、ai/、reporting/、frontend/、tooling/ 子目录与 __init__.py
- [x] 按分组表移动 23 个测试文件，共享设施留在 tests 根目录
- [x] 修正 test_spec_sync.py 与 test_selector_fixture.py 的 __file__ 路径计算
- [x] 全量 pytest 通过且用例数保持 278
- [x] 更新 AGENTS.md 与 .trae/rules/project_rules.md 记录测试分组约定
- [x] spec_sync --write/--check 通过，012 移动到 implemented/
