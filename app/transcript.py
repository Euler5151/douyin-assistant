"""主播语音转写：音频分片识别、文本存储与状态管理。

音频只在内存与 DashScope 请求体中存在，不落盘；本地只保存转写文本。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from app import config
from app.models import TranscriptSegment

logger = logging.getLogger(__name__)

Broadcast = Callable[[dict], Awaitable[None]]


class TranscriptStore:
    """转写文本的内存列表 + JSONL 追加存储。"""

    def __init__(self, file_path: Path = config.TRANSCRIPTS_FILE) -> None:
        self._segments: list[TranscriptSegment] = []
        self._lock = asyncio.Lock()
        self._file_path = file_path
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def file_path(self) -> Path:
        return self._file_path

    async def add(self, segment: TranscriptSegment) -> None:
        async with self._lock:
            self._segments.append(segment)
        try:
            with self._file_path.open("a", encoding="utf-8") as file:
                file.write(segment.model_dump_json() + "\n")
        except OSError as exc:
            logger.warning("转写落盘失败：%s", exc)

    def restore(self, segments: list[TranscriptSegment]) -> None:
        """启动时恢复历史转写：只写内存，不重复落盘。"""
        self._segments.extend(segments)

    async def get_recent(self, n: int) -> list[TranscriptSegment]:
        async with self._lock:
            return list(self._segments[-n:])

    async def get_all(self) -> list[TranscriptSegment]:
        async with self._lock:
            return list(self._segments)

    async def count(self) -> int:
        async with self._lock:
            return len(self._segments)


def load_transcript_history(
    file_path: Path = config.TRANSCRIPTS_FILE,
) -> list[TranscriptSegment]:
    """启动时从 JSONL 恢复转写文本。"""
    if not file_path.exists():
        return []
    segments: list[TranscriptSegment] = []
    try:
        with file_path.open("r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if not line:
                    continue
                try:
                    segments.append(TranscriptSegment.model_validate_json(line))
                except (ValidationError, json.JSONDecodeError):
                    logger.warning("跳过无法解析的转写行：%s", line[:80])
    except OSError as exc:
        logger.warning("读取转写文件失败：%s", exc)
    logger.info("从 %s 恢复 %d 条转写", file_path, len(segments))
    return segments


def extract_text(output) -> str:
    """从 qwen3-asr-flash 响应 output 中提取文本。"""
    if output is None:
        return ""
    choices = output.get("choices") if hasattr(output, "get") else None
    choices = choices or []
    texts: list[str] = []
    for choice in choices:
        message = choice.get("message") if hasattr(choice, "get") else None
        if not message:
            continue
        content = message.get("content") if hasattr(message, "get") else None
        for item in content or []:
            if not hasattr(item, "get"):
                continue
            text = item.get("text")
            if text:
                texts.append(text)
    return "".join(texts).strip()


class QwenASRService:
    """DashScope qwen3-asr-flash 语音识别。"""

    def __init__(self) -> None:
        self._model = config.DASHSCOPE_ASR_MODEL

    @property
    def ready(self) -> bool:
        return bool(config.DASHSCOPE_API_KEY)

    async def transcribe(self, wav_base64: str) -> str:
        """识别一段 WAV（16kHz 单声道）音频，返回文本。"""
        if not self.ready:
            raise RuntimeError("DASHSCOPE_API_KEY 未配置，请在 .env 中设置后重启")
        return await asyncio.to_thread(self._call, wav_base64)

    def _call(self, wav_base64: str) -> str:
        # 延迟导入，避免未使用语音功能时加载 DashScope 的弃用警告
        import dashscope

        response = dashscope.MultiModalConversation.call(
            model=self._model,
            api_key=config.DASHSCOPE_API_KEY,
            messages=[
                {
                    "role": "user",
                    "content": [{"audio": f"data:audio/wav;base64,{wav_base64}"}],
                }
            ],
            asr_options={"language": config.DASHSCOPE_ASR_LANGUAGE},
        )
        status_code = getattr(response, "status_code", None)
        if status_code != 200:
            message = getattr(response, "message", None) or "未知错误"
            raise RuntimeError(f"语音识别失败：{message}")
        return extract_text(getattr(response, "output", None))


class TranscriptService:
    """管理主播音频识别生命周期与状态。"""

    def __init__(
        self,
        store: TranscriptStore,
        collector,
        asr: QwenASRService,
        broadcast: Broadcast,
    ) -> None:
        self._store = store
        self._collector = collector
        self._asr = asr
        self._broadcast = broadcast
        self._state = "idle"
        self._last_error: str | None = None
        self._started_at: str | None = None
        self._updated_at = _now()

    @property
    def status(self) -> dict:
        return {
            "state": self._state,
            "model": config.DASHSCOPE_ASR_MODEL,
            "last_error": self._last_error,
            "started_at": self._started_at,
            "updated_at": self._updated_at,
        }

    async def start(self) -> dict:
        """开始捕获主播音频并识别。"""
        if self._state == "running":
            return self.status
        if not self._collector.running:
            raise RuntimeError("请先开始监听直播间")
        if not self._asr.ready:
            raise RuntimeError("DASHSCOPE_API_KEY 未配置，请在 .env 中设置后重启")
        try:
            await self._collector.start_audio_capture(self.handle_chunk)
        except Exception as exc:  # noqa: BLE001
            self._state = "error"
            self._last_error = str(exc)
            self._updated_at = _now()
            await self._broadcast_status()
            raise
        self._state = "running"
        self._last_error = None
        self._started_at = _now()
        self._updated_at = self._started_at
        await self._broadcast_status()
        return self.status

    async def stop(self) -> dict:
        """停止音频采集；未开始时保持空闲，不广播多余状态。"""
        if self._state in ("idle", "stopped"):
            return self.status
        await self._collector.stop_audio_capture()
        self._state = "stopped"
        self._updated_at = _now()
        await self._broadcast_status()
        return self.status

    async def handle_chunk(self, payload: dict) -> None:
        """处理页面音频分片：静音跳过，识别成功写入转写与推送。"""
        if self._state not in ("running", "error"):
            return
        rms = float(payload.get("rms") or 0)
        if rms < config.AUDIO_SILENCE_RMS:
            return
        wav_base64 = payload.get("wav")
        if not wav_base64:
            return

        try:
            text = await self._asr.transcribe(str(wav_base64))
        except Exception as exc:  # noqa: BLE001
            logger.warning("主播语音识别失败：%s", exc)
            self._state = "error"
            self._last_error = str(exc)
            self._updated_at = _now()
            await self._broadcast_status()
            return

        if not text:
            return

        recovered = self._state == "error"
        created_at = _now()
        started_at = str(payload.get("started_at") or created_at)
        ended_at = str(payload.get("ended_at") or created_at)
        digest = hashlib.md5(
            f"{started_at}|{ended_at}|{text}".encode("utf-8")
        ).hexdigest()[:16]
        segment = TranscriptSegment(
            id=digest,
            text=text,
            started_at=started_at,
            ended_at=ended_at,
            created_at=created_at,
            source=config.DASHSCOPE_ASR_MODEL,
        )
        await self._store.add(segment)
        self._state = "running"
        self._last_error = None
        self._updated_at = created_at
        await self._broadcast({"type": "transcript", "data": segment.model_dump()})
        if recovered:
            await self._broadcast_status()

    async def _broadcast_status(self) -> None:
        await self._broadcast({"type": "transcript_status", "data": self.status})


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
