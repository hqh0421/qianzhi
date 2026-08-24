#!/usr/bin/env python3
"""运行 Agent Harness 场景包。

Usage:
    cd backend
    uv run python ../scripts/run-scenario.py ../agent-scenarios/forex-assistant
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

# 把 backend 加入路径，使得可以从项目根目录直接运行
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.core.agent.harness.scenarios import ScenarioLoader, ScenarioRunner


async def main() -> int:
    parser = argparse.ArgumentParser(description="运行 Agent Harness 场景包")
    parser.add_argument("path", help="场景包目录路径")
    parser.add_argument("--demo", default=None, help="指定 demo 名称（当前仅支持默认 demo）")
    args = parser.parse_args()

    package = ScenarioLoader().load(args.path)
    runner = ScenarioRunner()
    result = await runner.run_demo(package, demo_name=args.demo)

    print(f"\n场景包: {package.name} ({package.id})")
    print(f"结果: {'PASS' if result.ok else 'FAIL'}")
    if result.errors:
        print("错误:")
        for err in result.errors:
            print(f"  - {err}")
    print("\n步骤详情:")
    for step in result.step_results:
        print(f"  步骤 {step.get('id')}: {'OK' if step.get('ok') else 'FAIL'} "
              f"tools={step.get('tool_calls', [])}")
        for err in step.get("errors", []):
            print(f"    - {err}")

    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
