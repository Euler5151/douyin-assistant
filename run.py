"""启动入口：运行 FastAPI 应用并自动打开本地页面。

用法：
    python run.py [--host 127.0.0.1] [--port 8765] [--no-open]
"""

from __future__ import annotations

import argparse
import logging
import threading
import webbrowser

import uvicorn

from app.config import DEEPSEEK_API_KEY

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
logger = logging.getLogger("run")


def open_browser_later(url: str, delay: float = 1.5) -> None:
    """延迟打开浏览器，等服务启动完成。"""

    def _open() -> None:
        webbrowser.open(url)

    threading.Timer(delay, _open).start()


def main() -> None:
    parser = argparse.ArgumentParser(description="抖音直播间评论助手")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    parser.add_argument("--port", type=int, default=8765, help="监听端口")
    parser.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()

    if not DEEPSEEK_API_KEY:
        logger.warning("DEEPSEEK_API_KEY 未配置，AI 问答功能不可用（请在 .env 中配置）")
    else:
        logger.info("DEEPSEEK_API_KEY 已加载，AI 问答就绪")

    url = f"http://{args.host}:{args.port}"
    logger.info("服务启动：%s", url)
    if not args.no_open:
        open_browser_later(url)

    uvicorn.run("app.main:app", host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
