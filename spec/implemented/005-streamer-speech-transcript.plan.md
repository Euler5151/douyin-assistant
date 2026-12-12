# Spec 005 实施计划

对应规格：[spec/005](005-streamer-speech-transcript.md)
> 备注：桌面端真实直播间转写通过，移动端未适配
范围：桌面端“主播”标签页、页面音频捕获、DashScope `qwen3-asr-flash` 转写与本地存储。

## P0：可行性验证（已完成）

- [x] 测试房间改为 `https://live.douyin.com/278228793217`，确认正在直播。
- [x] 采集器与验证浏览器加 `--mute-audio`，确认静音输出下 `video.captureStream()` 仍有音频轨道。
- [x] 录制 6 秒 16kHz 单声道 WAV，RMS 0.119。
- [x] 用 `qwen3-asr-flash` + data URL 识别成功，返回真实文本。
- [x] 确认 `paraformer-realtime-v2`/`qwen3-asr-flash-realtime` 当前 SDK 回调不可用，本轮不采用。

## P1：后端采集、识别与存储

- [x] 配置：DashScope 密钥、模型、分段长度、采样率、静音阈值、转写文件路径。
- [x] 采集器：页面音频采集脚本、开始/停止方法、音频分片回调。
- [x] 转写服务：`TranscriptStore` JSONL 持久化、`QwenASRService`、启动/停止与分片处理。
- [x] API：`GET /api/transcript`、`POST /api/transcript/start`、`POST /api/transcript/stop`。
- [x] WebSocket：`transcript` 新片段与 `transcript_status` 状态推送。
- [x] 停止监听时自动停止音频采集。
- [x] 测试：存储、分片、静音跳过、ASR 失败、API 负向用例、采集器脚本契约。

## P2：桌面端“主播”标签页

- [x] 在评论/洞察/行动旁新增“主播”标签，含计数徽标。
- [x] 状态区、开始/停止按钮、转写列表、空状态与错误提示。
- [x] 新片段自动追加；用户上滚时不强制回到底部。
- [x] 页面刷新后从 API 恢复状态与最近转写。
- [x] 仅做桌面端布局，不新增移动端专门适配。

## P3：验证与回归

- [x] `python -m pytest -q` 全绿（217 项）。
- [x] 真实直播间：静音启动、开始识别、出现转写、停止识别、停止监听。
- [x] 负向：未监听、无音频轨道、缺少密钥、ASR 失败。
- [x] 刷新页面与重启应用后转写恢复。
- [x] 确认 `data/transcripts.jsonl` 只有文本，没有音频文件。
- [x] 现有评论、AI 证据链、洞察、行动与报告不回归。

## 2026-12-09 验证记录

- 真实直播间：`https://live.douyin.com/278228793217`，22:57–22:58。
- 静音启动：浏览器使用 `--mute-audio`，页面仍成功捕获 1 个音频轨道。
- 转写：`qwen3-asr-flash` 生成 6 段文本，主播页标签计数从 0 增至 6；状态从“识别中”正确切换到“已停止”。
- 并行采集：同一时段评论计数从 12 增至 57，说明评论采集与语音转写可同时运行。
- 页面控制台无错误；停止识别后已生成的转写不丢失。
- 持久化：重启应用后 `GET /api/transcript` 返回 6 段历史；`data/transcripts.jsonl` 只有文本，`data/` 下没有 wav/webm/pcm/mp3/opus/ogg 音频文件。
- 未验证：移动端布局（本轮明确不做）；不同声卡、直播间切换与长时间运行的稳定性。

## 涉及文件

- `app/config.py`：DashScope 与音频参数。
- `app/models.py`：转写片段与请求响应契约。
- `app/collector.py`：音频采集脚本与回调。
- 新增 `app/transcript.py`：转写存储、ASR 服务与生命周期。
- `app/main.py`：转写 API、WebSocket 推送、停止监听联动。
- `app/static/index.html`：主播标签页与转写列表。
- `tests/`：转写存储、服务、API、采集器与前端契约。

## 风险与停止条件

- 页面捕获失败时停止本轮识别并展示明确原因，不继续猜测或伪造文本。
- ASR 连续失败时保留错误状态，允许用户手动重试；不把空结果写成主播发言。
- 音频分片只存在于内存与请求体，不写入本地磁盘。
