"""10/W4 真实网页闭环验证：统一质量评分 + 确定性降级链。

用法（backend 目录下）：
    python ../scripts/diag/w4_degradation_realweb_20261125.py

覆盖三类真实站点：
1. 静态站：web_fetch 直接高质量命中，不升级；
2. JS 壳站：web_fetch 识别应用壳 → web_retrieve 按 站内API→浏览器发现→只读RPA 升级；
3. 单工具降级链：对 JS 壳站直接观察 web_retrieve 的 escalations/toolCalls 留痕。

输出：每例打印 ok / route / quality / escalations / errorCode 摘要 JSON。
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / ".venv" / "Lib" / "site-packages"))

from app.core.agent.tools.web_fetch import _web_fetch  # noqa: E402
from app.core.agent.tools.web_retrieval import _web_retrieve  # noqa: E402

STATIC_URL = "https://www.cctv.com/"
JS_SHELL_URL = "https://www.chinacar.com.cn/"
LOW_QUALITY_URL = "https://www.gov.cn/lianbo/bumen/index.htm"


def _brief(result) -> dict:  # noqa: ANN001
    data = result.data if isinstance(result.data, dict) else {}
    quality = data.get("quality") if isinstance(data.get("quality"), dict) else {}
    route = data.get("route") if isinstance(data.get("route"), dict) else None
    brief = {
        "ok": result.ok,
        "summary": result.summary[:120],
        "qualityLevel": quality.get("level"),
        "qualityScore": quality.get("score"),
        "qualityReasons": quality.get("reasons"),
        "requiresBrowser": data.get("requiresBrowser"),
        "textChars": len(str(data.get("text") or "")),
        "candidateApiCount": len(data.get("candidateApis") or []),
        "errorCode": data.get("errorCode"),
        "stage": data.get("stage"),
    }
    if route is not None:
        brief["route"] = {
            "selectedRoute": route.get("selectedRoute"),
            "reasonCode": route.get("reasonCode"),
            "outcomeCode": route.get("outcomeCode"),
            "escalated": route.get("escalated"),
            "escalations": route.get("escalations"),
        }
        brief["toolCallChain"] = [call.get("name") for call in data.get("toolCalls") or []]
    return brief


async def main() -> None:
    report: dict[str, dict] = {}

    print("== 案例 1：静态站 web_fetch（应高质量、不升级）==", flush=True)
    static_fetch = await _web_fetch({"url": STATIC_URL, "timeout_seconds": 15}, None)
    report["static_web_fetch"] = _brief(static_fetch)
    print(json.dumps(report["static_web_fetch"], ensure_ascii=False, indent=2), flush=True)

    print("== 案例 2：JS 壳站 web_fetch（应识别应用壳 + 站内 API 候选）==", flush=True)
    shell_fetch = await _web_fetch({"url": JS_SHELL_URL, "timeout_seconds": 15}, None)
    report["shell_web_fetch"] = _brief(shell_fetch)
    print(json.dumps(report["shell_web_fetch"], ensure_ascii=False, indent=2), flush=True)

    print("== 案例 3：JS 壳站 web_retrieve 全链（确定性降级链 + 留痕）==", flush=True)
    chain = await _web_retrieve(
        {"url": JS_SHELL_URL, "mode": "auto", "intent": "read", "timeout_seconds": 100},
        None,
    )
    report["shell_web_retrieve"] = _brief(chain)
    print(json.dumps(report["shell_web_retrieve"], ensure_ascii=False, indent=2), flush=True)

    print("== 案例 4：低质量静态页 web_retrieve（应按 low_quality_extraction 升级）==", flush=True)
    lowq = await _web_retrieve(
        {"url": LOW_QUALITY_URL, "mode": "auto", "intent": "read", "timeout_seconds": 100},
        None,
    )
    report["lowquality_web_retrieve"] = _brief(lowq)
    print(json.dumps(report["lowquality_web_retrieve"], ensure_ascii=False, indent=2), flush=True)

    out = Path(__file__).with_suffix(".json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"报告已写入 {out}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
