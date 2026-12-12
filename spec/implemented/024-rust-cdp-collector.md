# Spec 024：Rust 浏览器采集器（CDP）

## 背景

现有采集器使用 Python Playwright 驱动 Microsoft Edge，依赖 `expose_function` 接收页面评论与音频分片。Rust 版本改用 chromiumoxide 通过 CDP 驱动同一浏览器，并复用既有页面脚本与选择器。

## 目标

1. Rust 实现 Edge 持久化上下文启动、页面打开、登录窗口与诊断快照。
2. 复用弹幕容器候选、评论项提取、页面健康诊断与音频采集脚本。
3. 保持评论去重、批处理间隔、健康字段、错误文案与音频分片语义不变。
4. 通过 `CollectorControl` 接口接入服务层，测试使用替身，不依赖真实浏览器。

## 功能契约

### 浏览器

- 复用系统 Microsoft Edge（不下载 Chromium），有头模式，持久化用户数据目录 `browser_data/`。
- 启动参数包含 `--disable-blink-features=AutomationControlled`，语言 `zh-CN`，视口 1600x900。
- 注入脚本将 `navigator.webdriver` 置为 `undefined`。
- 页面打开使用 `domcontentloaded` 语义，30 秒超时；失败清理浏览器并抛出可读错误。

### 评论采集

- 打开直播间后隐藏登录遮罩，注入定时器兜底。
- 轮询候选容器选择器最多 20 秒；命中后安装 MutationObserver 与提取函数。
- 提取项包含昵称与内容，附最多 5 个表情 alt 文本；内容为空或同批重复项跳过。
- 评论 id：`md5("昵称|内容")`；全局已见集合去重，重复内容不再产生新评论。
- 时间戳为收到批次的本地时间（秒级）。
- 每 200 毫秒把待处理评论作为一个批次回调；回调失败只记录警告。
- 未找到容器时保存 `container_not_found` 诊断快照，停止浏览器，并返回包含诊断路径的固定长文案。

### 页面回调

- Playwright `expose_function` 改为 CDP `Runtime.addBinding` 与 `EventBindingCalled` 事件：页面脚本仍调用 `window.__onNewComments(JSON.stringify(items))` 与 `window.__onAudioChunk(...)`，Rust 监听绑定事件并把载荷送入评论与音频通道。
- 对外可观察行为（批次、去重、时间戳、200 毫秒节流）保持一致；该差异仅为内部机制，不作为契约变化。

### 健康与诊断

- 健康字段：`browser_open`、`monitoring`、`login`、`page`、`live_status`、`unavailable_hint`、`selectors`、`diagnostics_path`、`checked_at`、`error`。
- 浏览器未打开：登录 `{logged_in:null,hint:null}`，页面标题与 URL 为 null，状态 `unknown`，选择器为空。
- 登录判定：页面文本命中登录提示为未登录；命中头像选择器为已登录；否则未知。
- 可用性：命中容器为 available；命中不可用文案为 unavailable；否则 unknown。
- 诊断快照目录 `data/diagnostics/diagnostic-<时间戳>/`，保存 `page.html` 与两空格缩进、中文不转义的 `report.json`。
- 登录窗口打开 `https://www.douyin.com/` 并置前；运行中拒绝。

### 音频

- 从 video 元素 `captureStream()` 取音频，重采样 16kHz 单声道，按 6 秒分片编码 WAV。
- RMS 低于 0.003 的静音分片丢弃；音频不落盘。
- 启动失败返回 `{ok:false,error}`；页面关闭时停止音频静默返回。

## 非目标

- 不重新校准选择器，不改变页面脚本逻辑。
- 不改为无头模式，不引入浏览器下载。
- 不新增代理、验证码或登录自动化。

## 验收标准

- Rust 编译且 `CollectorControl` 假实现可驱动服务层集成测试。
- 页面脚本字符串与 Python 版本语义一致；评论去重、批次与健康字段单元测试通过。
- 真实直播间启动、登录与诊断快照为“未验证”，需用户环境执行并记录时间、房间、条数。

## 未验证项

- 真实 Edge 启动、抖音页面结构、登录态与音频轨道可用性。
- 页面关闭、浏览器崩溃与手动登录等交互场景。
