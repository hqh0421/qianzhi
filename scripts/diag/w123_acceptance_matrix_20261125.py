"""10/W1+W3+W4 验收：真实站点矩阵采样（浏览器渲染腿可用时含 browser_network_discover）。

矩阵口径（模块 10 §2.3 固定回归集的真实采样，部署前可达子集）：
1. 静态高质量站 —— 期望 ok + quality high/medium，不升级
2. 门户/低质量站 —— 期望按质量门升级（low_quality_extraction / javascript_render_required）
3. 反爬 403 站 —— 期望稳定码（http_forbidden / connect_error）
4. 不可达站 —— 期望 connect_timeout，且绝不升级浏览器
5. GBK/中文编码站 —— 期望正确解码非乱码
6. W2 URL 契约 —— 同 URL 指纹一致性 + 归一化去重
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / ".venv" / "Lib" / "site-packages"))

from app.core.agent.tools.url_contract import url_fingerprint, normalize_url  # noqa: E402
from app.core.agent.tools.web_retrieval import _web_retrieve  # noqa: E402
from app.core.agent.tools.web_fetch import _web_fetch  # noqa: E402

MATRIX = [
    {"case": "static_high", "url": "https://www.news.cn/", "expect": "ok+quality>=medium"},
    {"case": "portal_medium", "url": "https://www.cctv.com/", "expect": "ok+quality>=medium"},
    {"case": "lowquality_escalate", "url": "https://www.gov.cn/lianbo/bumen/index.htm", "expect": "escalated+render_sufficient"},
    {"case": "anti_crawler", "url": "https://www.chinacar.com.cn/", "expect": "stable_code_no_escalation"},
    {"case": "unreachable", "url": "https://www.caam.org.cn/", "expect": "connect_timeout_no_escalation"},
    {"case": "gbk_site", "url": "https://www.zhonghuashu.com/", "expect": "decoded_cjk_or_stable_code"},
]


def _brief_fetch(result) -> dict:
    data = result.data if isinstance(result.data, dict) else {}
    quality = data.get("quality") if isinstance(data.get("quality"), dict) else {}
    return {
        "ok": result.ok,
        "errorCode": data.get("errorCode"),
        "stage": data.get("stage"),
        "outcome": data.get("outcome"),
        "qualityLevel": quality.get("level"),
        "qualityScore": quality.get("score"),
        "requiresBrowser": data.get("requiresBrowser"),
        "candidateApis": len(data.get("candidateApis") or []),
        "textChars": len(str(data.get("text") or "")),
        "encoding": data.get("encoding"),
        "cjkSample": str(data.get("text") or "")[:24],
    }


def _brief_retrieve(result) -> dict:
    data = result.data if isinstance(result.data, dict) else {}
    route = data.get("route") if isinstance(data.get("route"), dict) else {}
    quality = data.get("quality") if isinstance(data.get("quality"), dict) else {}
    return {
        "ok": result.ok,
        "errorCode": data.get("errorCode"),
        "route": {
            "selectedRoute": route.get("selectedRoute"),
            "reasonCode": route.get("reasonCode"),
            "outcomeCode": route.get("outcomeCode"),
            "escalated": route.get("escalated"),
            "escalationCount": len(route.get("escalations") or []),
        },
        "chain": [call.get("name") for call in data.get("toolCalls") or []],
        "qualityLevel": quality.get("level"),
    }


async def main() -> None:
    report: dict[str, dict] = {}

    print("== W2：URL 契约（归一化 + 指纹）==", flush=True)
    u1 = "https://www.news.cn/politics/?utm_source=x#section"
    u2 = "https://www.news.cn/politics/"
    report["url_contract"] = {
        "fingerprint_match": url_fingerprint(u1) == url_fingerprint(u2),
        "normalized": normalize_url(u1),
        "fingerprint": url_fingerprint(u1)[:8],
    }
    print(json.dumps(report["url_contract"], ensure_ascii=False), flush=True)

    for item in MATRIX:
        name = item["case"]
        print(f"== {name}: {item['url']} （期望 {item['expect']}）==", flush=True)
        fetched = await _web_fetch({"url": item["url"], "timeout_seconds": 15}, None)
        brief = _brief_fetch(fetched)
        # 单工具直接读取不足以走降级链的站，用 web_retrieve 跑全链
        retrieved = await _web_retrieve(
            {"url": item["url"], "mode": "auto", "intent": "read", "timeout_seconds": 90},
            None,
        )
        brief["retrieve"] = _brief_retrieve(retrieved)
        report[name] = brief
        print(json.dumps(brief, ensure_ascii=False), flush=True)

    out = Path(__file__).with_suffix(".json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"验收报告已写入 {out}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
