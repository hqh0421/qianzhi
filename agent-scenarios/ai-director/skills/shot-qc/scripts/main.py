#!/usr/bin/env python3
"""千智平台技能执行入口（shot-qc）。

平台通过 run_user_skill 调用本文件：参数从 QIANZHI_SKILL_INPUT 读 JSON，
产物（shots/status.csv）只写 QIANZHI_SKILL_OUTPUT_DIR 之下的工程目录。

入参 JSON 字段：
  {"command": "init",   "episode": "ep01", "script": "可选，分镜表路径", "force": false}
  {"command": "set",    "episode": "ep01", "shot": "S01", "status": "image_approved",
   "note": "可选备注", "fail": "可选，失败类型"}
  {"command": "report", "episode": "ep01"}

status 取值：planned / image_ready / image_approved / video_generated /
video_approved / edited / rework；fail 取值：character_drift / motion_artifact /
camera_mismatch / continuity_error / style_mismatch。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qc  # noqa: E402


def _build_argv(params: dict) -> list[str]:
    cmd = params.get("command")
    episode = str(params.get("episode") or "").strip()
    if not episode:
        raise ValueError("缺少 episode（集名，如 ep01）")
    if cmd == "init":
        argv = ["init", episode]
        if params.get("script"):
            argv += ["--script", str(params["script"])]
        if params.get("force"):
            argv += ["--force"]
        return argv
    if cmd == "set":
        status = str(params.get("status") or "").strip()
        if not status:
            raise ValueError("set 缺少 status")
        argv = ["set", episode, str(params.get("shot") or "").strip(), status]
        if params.get("fail"):
            argv += ["--fail", str(params["fail"])]
        if params.get("note"):
            argv += ["--note", str(params["note"])]
        return argv
    if cmd == "report":
        return ["report", episode]
    raise ValueError(f"未知 command：{cmd}（可选 init/set/report）")


def main() -> int:
    raw = os.environ.get("QIANZHI_SKILL_INPUT") or "{}"
    try:
        params = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"QIANZHI_SKILL_INPUT 不是合法 JSON：{exc}", file=sys.stderr)
        return 2
    if not isinstance(params, dict):
        print("QIANZHI_SKILL_INPUT 必须是 JSON 对象", file=sys.stderr)
        return 2
    try:
        argv = _build_argv(params)
    except ValueError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return 2
    print(json.dumps({"skill": "shot-qc", "command": params.get("command"),
                      "episode": params.get("episode")}, ensure_ascii=False))
    return qc.main(argv)


if __name__ == "__main__":
    sys.exit(main())
