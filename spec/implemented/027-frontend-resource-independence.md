# Spec 027：前端资源独立（P2）

## 背景

Spec 026 将前端资源独立列为 P2：当前单页前端位于 `app/static/index.html`，与 Python 应用目录耦合；Rust 后端通过 `<base-dir>/app/static` 只读服务同一文件。用户已明确要求执行 P2。

## 目标

1. 将前端单页移动到独立目录 `web/index.html`，内容逐字不变。
2. Python 与 Rust 后端统一从 `<base-dir>/web` 提供静态页面。
3. 契约测试临时工作区同步复制 `web/`，保持双后端测试一致。
4. 更新项目结构与运行文档中的静态路径引用。

## 功能契约

- `web/index.html` 与移动前 `app/static/index.html` 的 SHA-256 完全一致。
- Python：`app/main.py` 的静态目录为 `<base-dir>/web`，`/` 与 `/index.html` 行为不变。
- Rust：`server.rs` 的静态目录为 `<base-dir>/web`，`/` 与 `/index.html` 行为不变。
- 契约测试：启动 Python 或 Rust 后端前，把 `web/` 复制到临时工作区；测试仍不读写真实项目静态资源以外的数据。
- `/` 返回 `text/html` 页面，`/index.html` 可直接访问，未知静态路径返回 404。
- 前端 API、WebSocket 与 SSE 调用路径不变。

## 非目标

- 不修改前端 HTML、CSS、JavaScript 内容与视觉表现。
- 不拆分 `index.html` 为多个静态文件，不引入前端构建步骤或 CDN。
- 不修改 API、WebSocket、SSE 契约与数据文件格式。
- 不删除 Python 后端，不执行 Spec 026 的 P3。

## 文件变更

允许修改：

- `app/main.py`：静态目录改为 `BASE_DIR / "web"`。
- `server/src/server.rs`：静态目录改为 `<base-dir>/web`。
- `tests/contract/conftest.py`：临时工作区复制 `web/`。
- `AGENTS.md`、`README.md`：仅更新静态路径引用。
- 新增 `web/index.html`，删除 `app/static/index.html`（移动而非复制）。

## 验收标准

- 移动前后 `index.html` 的 SHA-256 一致。
- 61 条契约测试对 Python 与 Rust 双跑通过。
- 29 条 Rust 测试通过，`cargo build --release` 成功。
- `python -m pytest -q` 全部通过。
- `python scripts/spec_sync.py --check` 通过。
- 代码与文档中文无乱码、无 emoji。

## 未验证项

- 页面视觉与交互沿用既有实现，未做真实浏览器回归；移动不改变文件内容。
