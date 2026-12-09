"""Windows 冒烟专用 uvicorn 启动器（v3.0.1 活动栈冒烟口径）。

psycopg async 与 uvicorn 的 ProactorEventLoop 不兼容（uvicorn
``asyncio_loop_factory`` 在 win32 显式返回 Proactor）。本启动器绕过
``Server.run`` 的 loop_factory，进程级设 SelectorEventLoopPolicy 后自管
事件循环跑 ``server.serve()``——仅供本地冒烟；生产 Linux 走容器内标准
uvicorn 入口（无 win32 分支，不受影响）。

用法：python scripts/diag/run_smoke_uvicorn.py [port]
"""

from __future__ import annotations

import asyncio
import sys


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8710
    import uvicorn

    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    config = uvicorn.Config(
        "app.main:app",
        host="127.0.0.1",
        port=port,
        loop="asyncio",
        log_level="info",
    )
    server = uvicorn.Server(config)
    try:
        loop.run_until_complete(server.serve())
    finally:
        loop.close()


if __name__ == "__main__":
    main()
