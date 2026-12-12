# Spec 016 实施计划：采集器浏览器初始化特征测试

- [x] 新增浏览器初始化特征测试：复用上下文、关闭页面重建、启动参数与回调绑定
- [x] 复核 app 全量覆盖率，确认无剩余缺口
- [x] 全量回归、spec 同步、提交并推送

## 验证记录

- 新增 `tests/collector/test_collector_browser.py`，用替身替换 `async_playwright` 与持久化上下文，不启动真实浏览器。
- 锁定行为：已有上下文直接复用；页面关闭后新建并绑定 `__onNewComments`、`__onAudioChunk`；首次启动使用 `msedge`、有头、`zh-CN`、1600x900、`BROWSER_DATA_DIR`，注入 `navigator.webdriver` 掩码脚本；上下文无页面时新建；第二次调用不重复启动。
- `pytest --cov=app`：app 总覆盖率 100%（collector.py 94% -> 100%，其余模块保持 100%）。
