# Spec 016：后端特征测试补充：采集器浏览器初始化

## 背景

Spec 014 完成后，`app` 全量覆盖率 99%，唯一剩余缺口是 `app/collector.py` 的 `_ensure_browser`（552-582 行）：真实 Playwright 启动流程没有特征测试。该方法是采集器的启动入口，包含可观察的隐式行为：复用持久化上下文、页面关闭后重建并重新绑定回调、首次启动的 Edge 参数、`navigator.webdriver` 掩码脚本与注册页面回调。缺少测试会在后续重构时产生行为漂移风险。

## 目标

- 用替身替换 `async_playwright` 与浏览器上下文，为 `_ensure_browser` 编写特征测试，不启动真实浏览器。
- 锁定以下现状行为：
  1. 已有上下文且页面可用时直接返回，不重复启动。
  2. 已有上下文但页面已关闭时新建页面，并绑定 `__onNewComments` 与 `__onAudioChunk` 回调。
  3. 首次启动使用 `msedge` 有头模式、`zh-CN`、1600x900 视口与 `BROWSER_DATA_DIR` 持久化目录，并注入 `navigator.webdriver` 掩码脚本。
  4. 上下文没有页面时新建页面；第二次调用复用已启动的上下文。
- 复核 `app` 全量覆盖率，确认除真实浏览器启动外无剩余缺口。

## 非目标

- 不修改 `app/collector.py` 任何实现。
- 不启动真实 Microsoft Edge，不做真实直播间采集验证。
- 不测试 Playwright 自身行为。

## 验收标准

- 新增测试全部通过，且不依赖真实浏览器与网络。
- 既有测试与断言不做修改。
- `app` 总覆盖率达到 100%；全量 `python -m pytest -q` 通过；`spec_sync --check` 通过。

## 验证范围与未验证项

- 特征测试以替身覆盖 `_ensure_browser` 的分支与参数，真实 Edge 启动与页面结构变化不在本规格验证范围。
