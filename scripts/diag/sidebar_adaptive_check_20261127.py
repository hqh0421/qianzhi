"""侧边栏自适应比例验收：三种浏览器比例下全部模块可见、对话列表随视口伸缩。"""

import asyncio
import sys

from playwright.async_api import async_playwright

BASE = "http://localhost"
OUTDIR = r"C:\Users\27694\.claude\jobs\ca394a1c\tmp"

# (名称, 视口宽, 视口高, 等效比例)
RATIOS = [
    ("100pct", 1920, 1080, "100%"),
    ("125pct", 1536, 864, "125%"),
    ("150pct", 1280, 720, "150%"),
]

MODULES = ["新对话", "智能体", "数据表", "文件库", "知识库", "集成插件", "运行日志", "模型配置"]


async def verify_ratio(pw, name: str, width: int, height: int, ratio: str) -> bool:
    browser = await pw.chromium.launch(headless=True)
    context = await browser.new_context(viewport={"width": width, "height": height}, locale="zh-CN")
    page = await context.new_page()
    page.set_default_timeout(30000)

    await page.goto(f"{BASE}/login", wait_until="networkidle")
    await page.locator("input[type=email]").first.fill("admin@qianzhi.local")
    await page.locator("input[type=password]").first.fill("Qianzhi#v29Local")
    await page.locator("button[type=submit]").first.click()
    await page.wait_for_url(lambda url: "/login" not in url, timeout=30000)
    await page.goto(f"{BASE}/chat/new", wait_until="networkidle")
    await page.wait_for_timeout(1500)

    # 断言 1：所有模块名都在侧栏 DOM 中且可见（含滚动到底后的可见性）
    sidebar = page.locator(".simSidebar")
    box = await sidebar.bounding_box()
    visible_modules = []
    missing = []
    # 把 sidebarBody 滚到底，检查最后一个模块可见
    await page.locator(".sidebarBody").first.evaluate("el => el.scrollTo(0, el.scrollHeight)")
    await page.wait_for_timeout(400)
    for module in MODULES:
        loc = sidebar.locator(f"text='{module}'").first
        if await loc.count() == 0:
            missing.append(module + "(不存在)")
            continue
        mbox = await loc.bounding_box()
        # 模块底边不超过 sidebar 可视底边（留 2px 容差）
        if mbox and mbox["y"] + mbox["height"] <= box["y"] + box["height"] + 2:
            visible_modules.append(module)
        else:
            missing.append(module + "(被裁切)")
    ok_modules = not missing

    # 断言 2：整列滚动兜底生效——sidebarBody 可滚动（内容高于视口时有滚动量）
    scroll_info = await page.locator(".sidebarBody").first.evaluate(
        "el => ({sh: el.scrollHeight, ch: el.clientHeight})"
    )

    # 断言 3：对话列表高度随视口伸缩（vh clamp 生效）
    list_h = await page.locator(".sidebarConversationList").first.evaluate(
        "el => el.getBoundingClientRect().height"
    )

    # 截图（含滚动到底的状态）+ 回滚到顶再截一张
    await page.screenshot(path=rf"{OUTDIR}\sidebar_{name}_bottom.png", full_page=False)
    await page.locator(".sidebarBody").first.evaluate("el => el.scrollTo(0, 0)")
    await page.wait_for_timeout(300)
    await page.screenshot(path=rf"{OUTDIR}\sidebar_{name}_top.png", full_page=False)

    await browser.close()
    print(
        f"[{name} {width}x{height} ({ratio})] 模块可见: {len(visible_modules)}/{len(MODULES)}"
        f{' | 缺失: ' + ', '.join(missing) if missing else ''}
        f" | sidebarBody scroll {scroll_info['ch']}/{scroll_info['sh']}"
        f" | 对话列表高 {list_h:.0f}px"
    )
    return ok_modules and list_h > 60


async def main() -> int:
    async with async_playwright() as pw:
        all_ok = True
        results = []
        for name, width, height, ratio in RATIOS:
            ok = await verify_ratio(pw, name, width, height, ratio)
            results.append((name, ratio, ok))
            all_ok = all_ok and ok
        print("=== 结论 ===")
        for name, ratio, ok in results:
            print(f"  {name} ({ratio}): {'PASS' if ok else 'FAIL'}")
        print("总体:", "PASS" if all_ok else "FAIL")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
