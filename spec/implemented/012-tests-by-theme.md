# Spec 012：测试目录按主题分组

## 背景

`tests/` 目前平铺 23 个测试文件，随着模块增加，文件名前缀已经不足以表达归属，查找和维护成本上升。改为按主题/模块用子目录切分，同时保留共享的 `conftest.py`、`utils.py` 与 `fixtures/` 在根目录。

## 目标

1. 按主题建立测试子目录并归入现有文件：
   - `tests/api/`：HTTP 接口与 WebSocket 测试（6 个文件）。
   - `tests/collector/`：采集器与选择器快照测试（2 个文件）。
   - `tests/core/`：配置、模型、存储、转写、查询与连接管理测试（6 个文件）。
   - `tests/ai/`：AI 提供商、证据检索与规则洞察测试（3 个文件）。
   - `tests/reporting/`：报告与行动队列测试（2 个文件）。
   - `tests/frontend/`：前端静态契约测试（1 个文件）。
   - `tests/tooling/`：CLI、评测与规格同步工具测试（3 个文件）。
2. 共享设施保持在 `tests/` 根目录：`conftest.py`、`utils.py`、`fixtures/`。
3. 每个子目录新增空 `__init__.py`，保持 `tests.utils`、`tests.conftest` 绝对导入可用。
4. 修正依赖 `__file__` 计算项目根与夹具目录的两处代码：`test_spec_sync.py`、`test_selector_fixture.py`。
5. `AGENTS.md` 与 `.trae/rules/project_rules.md` 记录测试目录组织约定，供后续会话遵循。

## 非目标

- 不改任何测试断言、测试数据与业务代码。
- 不改 `pytest.ini` 的 `testpaths`、asyncio 配置。
- 不拆分单个测试文件内部结构。

## 验收标准

- `tests/` 根目录只保留 `conftest.py`、`utils.py`、`__init__.py`、`fixtures/` 与按主题划分的子目录。
- 全量 `python -m pytest -q` 通过，用例数与重组前一致（278）。
- `python scripts/spec_sync.py --check` 通过。
- `AGENTS.md` 与项目规则可查到测试分组约定。

## 验证范围与未验证项

- 以全量测试结果与目录清单为准。
- 约定是否被后续会话遵守属于流程约束，无法自动验证。

## 验证记录

- 目录：tests 根仅保留 conftest.py、utils.py、__init__.py、fixtures/ 与 7 个主题子目录；23 个测试文件已按分组归位。
- 路径：test_spec_sync.py 改为 parents[2]，test_selector_fixture.py 改为 parents[1]，夹具仍可命中。
- 测试：全量 278 passed；spec_sync --check 通过。

