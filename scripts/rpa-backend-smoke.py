"""Exercise the backend RPA tool against a real Steel/Worker stack."""

from __future__ import annotations

import asyncio
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.agent.tools.web_retrieval import _cancel_browser_task, _run_browser_task


async def main(url: str, objective: str) -> None:
    identity = {
        "actor_user_id": "rpa-smoke-user",
        "workspace_id": "rpa-smoke-workspace",
    }
    result = await _run_browser_task(
        {
            "url": url,
            "objective": objective,
            **identity,
        },
        None,
    )
    session_id = result.data.get("browserSessionId")
    try:
        evidence = {
            "ok": result.ok,
            "summary": result.summary,
            "status": result.data.get("status"),
            "reasonCode": result.data.get("reasonCode"),
            "hasBrowserSession": bool(session_id),
            "hasLiveView": bool((result.data.get("hostedBrowser") or {}).get("liveViewUrl")),
            "steps": [
                {
                    "action": step.get("action"),
                    "ok": step.get("ok"),
                    "stderr": str(step.get("stderr") or "")[:500],
                    "stdout": str(step.get("stdout") or "")[:500],
                }
                for step in result.data.get("steps") or []
            ],
        }
        print(json.dumps(evidence, ensure_ascii=False))
        if result.data.get("status") != "waiting_login":
            raise RuntimeError(f"expected waiting_login, got {result.data.get('status')}")
    finally:
        if session_id:
            await _cancel_browser_task(
                {"browser_session_id": session_id, **identity},
                None,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="https://github.com/login")
    parser.add_argument("--objective", default="打开登录页，不执行任何登录或提交操作")
    args = parser.parse_args()
    asyncio.run(main(args.url, args.objective))
