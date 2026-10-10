#!/usr/bin/env python3
"""千智平台技能执行入口（ip-character 工程脚本）。

平台通过 run_user_skill 调用本文件：参数从 QIANZHI_SKILL_INPUT 读 JSON，
产物（script.md / 角色卡 / status.csv 等）只写 QIANZHI_SKILL_OUTPUT_DIR 之下。

入参 JSON 字段：
  {"tool": "shortvideo", "argv": ["init", "ep01", "--character", "kunkun", "--title", "周一综合症"]}
  {"tool": "shortvideo", "argv": ["plan", "ep01"]}
  {"tool": "shortvideo", "argv": ["check", "ep01"]}
  {"tool": "character",  "argv": ["init", "kunkun", "--lock", "……"]}
  {"tool": "character",  "argv": ["lock", "kunkun"]}

tool 可选 shortvideo / character；argv 即两脚本各自的命令行参数
（本地 CLI 用法一致）。不要通过本入口调用 commands 子命令以外的生成命令——
生成类命令依赖本地 ipgen CLI 与密钥，平台内不可执行。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _dispatch(params: dict) -> int:
    tool = params.get("tool")
    argv = params.get("argv")
    if tool not in ("shortvideo", "character"):
        raise ValueError(f"未知 tool：{tool}（可选 shortvideo/character）")
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        raise ValueError("argv 必须是非空字符串数组")
    if tool == "shortvideo":
        import shortvideo
        return shortvideo.main(argv)
    import character
    return character.main(argv)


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
    print(json.dumps({"skill": "ip-character", "tool": params.get("tool")}, ensure_ascii=False))
    try:
        return _dispatch(params)
    except ValueError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
