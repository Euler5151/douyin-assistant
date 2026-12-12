"""契约测试共享设施：启动 Rust 后端进程，只用 HTTP/WS/SSE 断言行为。

每个测试模块使用独立临时工作区，种子数据写入 data/comments.jsonl 与
data/transcripts.jsonl，绝不读写项目真实 data/ 与 browser_data/。
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[2]

# 固定评论集：覆盖价格、库存、下单、商品、负面、重复提问、高频词、XSS 与公式注入。
STANDARD_COMMENTS: list[dict] = [
    {"id": "c0", "nickname": "小明", "content": "这个价格有点贵", "timestamp": "2026-10-12T09:50:00"},
    {"id": "c1", "nickname": "小红", "content": "有没有优惠", "timestamp": "2026-10-12T09:51:00"},
    {"id": "c2", "nickname": "小刚", "content": "库存还有吗", "timestamp": "2026-10-12T09:52:00"},
    {"id": "c3", "nickname": "小李", "content": "什么时候发货", "timestamp": "2026-10-12T09:53:00"},
    {"id": "c4", "nickname": "小王", "content": "已经下单了", "timestamp": "2026-10-12T09:54:00"},
    {"id": "c5", "nickname": "小明", "content": "这个价格有点贵", "timestamp": "2026-10-12T09:55:00"},
    {"id": "c6", "nickname": "小红", "content": "多少钱", "timestamp": "2026-10-12T09:56:00"},
    {"id": "c7", "nickname": "小刚", "content": "多少钱", "timestamp": "2026-10-12T09:57:00"},
    {"id": "c8", "nickname": "小李", "content": "尺码偏小 好看", "timestamp": "2026-10-12T09:58:00"},
    {"id": "c9", "nickname": "小王", "content": "质量差", "timestamp": "2026-10-12T09:59:00"},
    {"id": "c10", "nickname": "小明", "content": "喜欢这个颜色 好看", "timestamp": "2026-10-12T10:00:00"},
    {
        "id": "c11",
        "nickname": "小红",
        "content": "<script>alert(1)</script> 价格 好看",
        "timestamp": "2026-10-12T10:01:00",
    },
    {"id": "c12", "nickname": "小刚", "content": "=1+1 优惠", "timestamp": "2026-10-12T10:02:00"},
]

STANDARD_TRANSCRIPTS: list[dict] = [
    {
        "id": "t0",
        "text": "欢迎来到直播间",
        "started_at": "2026-10-12T09:49:00",
        "ended_at": "2026-10-12T09:49:06",
        "created_at": "2026-10-12T09:49:07",
        "source": "qwen3-asr-flash",
    },
    {
        "id": "t1",
        "text": "今天讲解新品",
        "started_at": "2026-10-12T09:49:10",
        "ended_at": "2026-10-12T09:49:16",
        "created_at": "2026-10-12T09:49:17",
        "source": "qwen3-asr-flash",
    },
]


class MockOpenAI:
    """OpenAI 兼容流式接口替身：记录请求体，返回固定分片。"""

    def __init__(self) -> None:
        self.chunks: list[str] = ["大家", "最关心", "价格"]
        self.requests: list[dict] = []
        self._lock = threading.Lock()
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
        self._httpd.mock = self  # type: ignore[attr-defined]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return int(self._httpd.server_address[1])

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> "MockOpenAI":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()

    def reset(self) -> None:
        with self._lock:
            self.requests.clear()

    def record(self, body: dict) -> None:
        with self._lock:
            self.requests.append(body)

    def snapshot(self) -> list[dict]:
        with self._lock:
            return list(self.requests)


class _MockHandler(BaseHTTPRequestHandler):
    """处理 /chat/completions，返回 OpenAI 兼容 SSE。"""

    protocol_version = "HTTP/1.0"

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            body = {"_raw": raw.decode("utf-8", errors="replace")}
        mock: MockOpenAI = self.server.mock  # type: ignore[attr-defined]
        mock.record({"path": self.path, "body": body})
        if self.path.rstrip("/") != "/chat/completions":
            self.send_response(404)
            self.end_headers()
            return
        payload = []
        for text in mock.chunks:
            chunk = {
                "id": "chatcmpl-contract",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": "deepseek-chat",
                "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}],
            }
            payload.append(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n")
        payload.append("data: [DONE]\n\n")
        data = "".join(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@dataclass
class Server:
    base_url: str
    ws_url: str
    workspace: Path
    process: subprocess.Popen
    log_path: Path
    mock: MockOpenAI

    def log_tail(self, limit: int = 4000) -> str:
        try:
            text = self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return text[-limit:]


def _write_jsonl(path: Path, items: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for item in items:
            file.write(json.dumps(item, ensure_ascii=False) + "\n")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _rust_binary() -> Path:
    override = os.environ.get("RUST_BINARY")
    candidates = [Path(override)] if override else []
    candidates.extend(
        [
            ROOT / "server" / "target" / "release" / "douyin-assistant.exe",
            ROOT / "server" / "target" / "debug" / "douyin-assistant.exe",
            ROOT / "server" / "target" / "release" / "douyin-assistant",
            ROOT / "server" / "target" / "debug" / "douyin-assistant",
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise RuntimeError(
        "未找到 Rust 后端二进制，请先运行 "
        "cargo build --manifest-path server/Cargo.toml"
    )


def _wait_ready(base_url: str, process: subprocess.Popen, log_path: Path) -> None:
    session = requests.Session()
    session.trust_env = False
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if process.poll() is not None:
            tail = ""
            try:
                tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            except OSError:
                pass
            raise RuntimeError(f"后端进程提前退出，退出码 {process.returncode}\n{tail}")
        try:
            response = session.get(f"{base_url}/api/status", timeout=0.5)
            if response.status_code == 200:
                session.close()
                return
        except requests.RequestException:
            pass
        time.sleep(0.1)
    session.close()
    process.terminate()
    raise RuntimeError("后端在 40 秒内未就绪")


def _start_server(
    workspace: Path,
    mock: MockOpenAI,
    comments: list[dict],
    transcripts: list[dict],
) -> Server:
    shutil.copytree(ROOT / "web", workspace / "web")
    _write_jsonl(workspace / "data" / "comments.jsonl", comments)
    _write_jsonl(workspace / "data" / "transcripts.jsonl", transcripts)

    port = _free_port()
    command = [
        str(_rust_binary()),
        "serve",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--no-open",
    ]

    env = os.environ.copy()
    env.update(
        {
            "DEEPSEEK_API_KEY": "contract-test-key",
            "DEEPSEEK_BASE_URL": mock.base_url,
            "DEEPSEEK_MODEL": "deepseek-chat",
            "DASHSCOPE_API_KEY": "",
            "DASHSCOPE_ASR_MODEL": "qwen3-asr-flash",
            "DASHSCOPE_ASR_LANGUAGE": "zh",
            "NO_PROXY": "127.0.0.1,localhost",
            "no_proxy": "127.0.0.1,localhost",
        }
    )
    log_path = workspace / "server.log"
    log_file = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        command,
        cwd=workspace,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        _wait_ready(base_url, process, log_path)
    except Exception:
        log_file.close()
        raise
    log_file.close()
    return Server(
        base_url=base_url,
        ws_url=f"ws://127.0.0.1:{port}/ws/comments",
        workspace=workspace,
        process=process,
        log_path=log_path,
        mock=mock,
    )


def _stop_server(server: Server) -> None:
    if server.process.poll() is None:
        server.process.terminate()
        try:
            server.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.process.kill()
            server.process.wait(timeout=5)


@pytest.fixture(scope="session")
def mock_openai() -> MockOpenAI:
    mock = MockOpenAI().start()
    yield mock
    mock.stop()


@pytest.fixture(scope="module")
def server(tmp_path_factory, mock_openai) -> Server:
    workspace = tmp_path_factory.mktemp("contract")
    instance = _start_server(workspace, mock_openai, STANDARD_COMMENTS, STANDARD_TRANSCRIPTS)
    yield instance
    _stop_server(instance)


@pytest.fixture(scope="module")
def empty_server(tmp_path_factory, mock_openai) -> Server:
    workspace = tmp_path_factory.mktemp("contract-empty")
    instance = _start_server(workspace, mock_openai, [], [])
    yield instance
    _stop_server(instance)


class Api:
    """轻量 HTTP 客户端：禁用系统代理，统一超时。"""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        self.session = requests.Session()
        self.session.trust_env = False

    def get(self, path: str, **params) -> requests.Response:
        return self.session.get(f"{self.base_url}{path}", params=params, timeout=20)

    def post(self, path: str, json_body=None) -> requests.Response:
        return self.session.post(f"{self.base_url}{path}", json=json_body, timeout=20)

    def delete(self, path: str) -> requests.Response:
        return self.session.delete(f"{self.base_url}{path}", timeout=20)

    def stream_sse(self, path: str, payload: dict):
        return self.session.post(
            f"{self.base_url}{path}",
            json=payload,
            timeout=30,
            stream=True,
        )

    def close(self) -> None:
        self.session.close()


@pytest.fixture()
def api(server) -> Api:
    client = Api(server.base_url)
    yield client
    client.close()


@pytest.fixture()
def empty_api(empty_server) -> Api:
    client = Api(empty_server.base_url)
    yield client
    client.close()


def parse_sse(response: requests.Response) -> list[dict]:
    """把 SSE 响应解析为 [{event, data}]，与 Python 测试工具语义一致。"""
    events: list[dict] = []
    current = {"event": "message", "data": ""}
    for raw in response.iter_lines(decode_unicode=True):
        if raw is None:
            continue
        line = raw if isinstance(raw, str) else raw.decode("utf-8")
        if line == "":
            if current["event"] != "message" or current["data"] != "":
                events.append(current)
            current = {"event": "message", "data": ""}
            continue
        if line.startswith("event:"):
            current["event"] = line[len("event:"):].strip()
        elif line.startswith("data:"):
            value = line[len("data:"):].strip()
            try:
                current["data"] = json.loads(value)
            except json.JSONDecodeError:
                current["data"] = value
    if current["event"] != "message" or current["data"] != "":
        events.append(current)
    return events
