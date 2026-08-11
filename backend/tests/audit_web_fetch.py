"""Run the platform web_fetch implementation against representative public pages."""

from __future__ import annotations

import argparse
import asyncio
import json

from app.core.agent.tools.dynamic_web import _web_api_fetch
from app.core.agent.tools.web_fetch import _web_fetch

CASES = [
    {
        "kind": "finance_article",
        "url": "https://finance.yahoo.com/markets/stocks/articles/major-us-stock-indexes-fared-202319898.html",
        "needles": ["S&P 500", "Dow Jones", "Nasdaq", "Russell 2000"],
    },
    {
        "kind": "finance_article_cn",
        "url": "https://www.news.cn/fortune/20260811/74a8a96604b3410bacfac2614213e2f4/c.html",
        "needles": ["累计成交超13000手", "107.72元人民币", "3.2万亿元", "记者 陈涵旸"],
    },
    {
        "kind": "finance_quote_dynamic",
        "url": "https://quote.eastmoney.com/sh600519.html",
        "needles": ["贵州茅台", "600519", "今开", "成交量"],
    },
    {
        "kind": "finance_quote_iflytek",
        "url": "https://quote.eastmoney.com/sz002230.html",
        "needles": ["科大讯飞", "002230", "今开", "成交量"],
    },
    {
        "kind": "finance_quote_iflytek_api",
        "tool": "web_api_fetch",
        "url": "https://push2.eastmoney.com/api/qt/stock/get",
        "query": {
            "secid": "0.002230",
            "fields": "f57,f58,f43,f44,f45,f46,f47,f48,f50,f60,f169,f170,f171,f86",
        },
        "needles": ["科大讯飞", "002230", "f43", "f86"],
    },
    {
        "kind": "general_news_article",
        "url": "https://www.news.cn/20260811/3527d253a59044c2a1bd20ec9041ec4f/c.html",
        "needles": ["679.0人民币", "781.53人民币", "4.2567人民币", "488.1泰铢"],
    },
    {
        "kind": "general_news_homepage",
        "url": "https://www.news.cn/",
        "needles": ["新闻", "新华"],
    },
    {
        "kind": "international_news_homepage",
        "url": "https://www.reuters.com/world/",
        "needles": ["World"],
    },
    {
        "kind": "technical_blog",
        "url": "https://developer.chrome.com/blog/chrome-at-io26",
        "needles": ["WebMCP", "Modern Web Guidance", "HTML-in-Canvas", "Gemini in Chrome"],
    },
    {
        "kind": "technical_documentation",
        "url": "https://docs.python.org/3/library/asyncio.html",
        "needles": ["asyncio", "coroutines", "event loop"],
    },
]


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", action="append", help="Only run selected case kind; repeatable")
    args = parser.parse_args()
    selected_cases = [case for case in CASES if not args.kind or case["kind"] in args.kind]
    reports = []
    for case in selected_cases:
        if case.get("tool") == "web_api_fetch":
            result = await _web_api_fetch(
                {
                    "url": case["url"],
                    "method": "GET",
                    "query": case["query"],
                    "max_chars": 20000,
                    "timeout_seconds": 30,
                },
                None,
            )
        else:
            result = await _web_fetch(
                {"url": case["url"], "maxChars": 30000, "timeoutSeconds": 30},
                None,
            )
        data = result.data or {}
        text = str(data.get("text") or "")
        quote = ((data.get("json") or {}).get("data") or {}) if isinstance(data.get("json"), dict) else {}
        reports.append(
            {
                **case,
                "ok": result.ok,
                "summary": result.summary,
                "statusCode": data.get("statusCode"),
                "finalUrl": data.get("finalUrl"),
                "title": data.get("title"),
                "contentType": data.get("contentType"),
                "encoding": data.get("encoding"),
                "textChars": data.get("textChars"),
                "rawTextChars": data.get("rawTextChars"),
                "truncated": data.get("truncated"),
                "requiresBrowser": data.get("requiresBrowser"),
                "quality": data.get("quality"),
                "needleHits": {needle: needle.casefold() in text.casefold() for needle in case["needles"]},
                "normalizedQuote": {
                    "symbol": quote.get("f57"),
                    "name": quote.get("f58"),
                    "price": quote.get("f43") / 100 if isinstance(quote.get("f43"), int) else None,
                    "previousClose": quote.get("f60") / 100 if isinstance(quote.get("f60"), int) else None,
                    "change": quote.get("f169") / 100 if isinstance(quote.get("f169"), int) else None,
                    "changePercent": quote.get("f170") / 100 if isinstance(quote.get("f170"), int) else None,
                    "timestamp": quote.get("f86"),
                } if quote else None,
                "head": text[:600],
                "tail": text[-600:],
                "errors": result.errors,
            }
        )
    print(json.dumps(reports, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
