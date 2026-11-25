"""B0 端到端验收（edu_v1 回流，一次性工具）。

链路（两腿都真实）：
  LLM 腿  — ModelScope DeepSeek 生成封面文案（标题/副标题/角标 JSON）
  导出腿 — 按 skill 语义 SVG 契约（references/semantic-svg.md §2/§3 canonical
           forms）确定性组装封面页 → svg_to_pptx.create_pptx_with_native_svg
           （含 infer_master_text_style_spec 结构化锚点）→ python-pptx 校验

用法：python -I scripts/diag/ppt_master_e2e_20261121.py "<主题>" <out_dir>
key 从 D:/AI/ZhiXu/.env 的 ZX_LLM_API_KEY 读取，不入库不回显。
"""
from __future__ import annotations

import html
import json
import re
import sys
import urllib.request
from pathlib import Path

ENV_PATH = Path("D:/AI/ZhiXu/.env")
SKILL_SCRIPTS = Path(__file__).resolve().parents[2] / "backend" / "builtin_skills" / "ppt-master" / "scripts"
TOPIC = sys.argv[1] if len(sys.argv) > 1 else "千智平台 B0 验收"
OUT_DIR = Path(sys.argv[2] if len(sys.argv) > 2 else ".")
MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
BASE = "https://api-inference.modelscope.cn/v1"


def load_key() -> str:
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if line.startswith("ZX_LLM_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("ZX_LLM_API_KEY not found")


def _chat(key: str, prompt: str, max_tokens: int) -> str:
    request = urllib.request.Request(
        f"{BASE}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        data=json.dumps(
            {
                "model": MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
            }
        ).encode("utf-8"),
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return (payload["choices"][0]["message"].get("content") or "").strip()


def llm_copy(key: str, topic: str) -> dict[str, str]:
    prompt = (
        f"为一页中文演示封面供稿。主题：「{topic}」。只输出 JSON："
        '{"title": "≤12字主标题", "subtitle": "≤18字副标题", "kicker": "≤6字角标"}，不要解释。'
    )
    raw = _chat(key, prompt, 600)
    start = raw.find("{")
    end = raw.rfind("}") + 1
    if start < 0 or end <= start:
        raise SystemExit(f"LLM 未返回 JSON：{raw[:200]}")
    try:
        copy = json.loads(raw[start:end])
    except json.JSONDecodeError:
        # 思考尾巴截断 JSON：从原文按行提取已完整输出的键，缺省兜底
        copy = {}
        for pair in ("title", "subtitle", "kicker"):
            found = re.search(rf'"{pair}"\s*:\s*"([^"]+)"', raw)
            if found:
                copy[pair] = found.group(1)
    copy.setdefault("title", topic[:12])
    copy.setdefault("subtitle", "端到端验收 · 2026-11")
    copy.setdefault("kicker", "QIANZHI")
    return {k: html.escape(str(copy.get(k, ""))) for k in ("title", "subtitle", "kicker")}


def contract_svg(copy: dict[str, str]) -> str:
    """按 references/semantic-svg.md §2/§3 canonical forms 组装封面页。

    根属性（master/layout 声明）+ master/layout 层原子 + title/body 两个
    carrier-bound slot（每个 slot 恰好一个 data-pptx-carrier 直接子元素）。
    所有原子为 root 直接子元素且 id 唯一；几何值取整数。
    """
    title = copy["title"]
    subtitle = copy["subtitle"]
    kicker = copy["kicker"]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" data-pptx-master="master-default" data-pptx-master-name="Default Master" data-pptx-layout="cover-kicker" data-pptx-layout-name="Cover Kicker">
<rect id="master-bg" data-pptx-layer="master" x="0" y="0" width="1280" height="720" fill="#0B2545"/>
<path id="layout-rule" data-pptx-layer="layout" d="M120 620H1160" stroke="#8FA6BF" stroke-width="2" opacity="0.6"/>
<rect id="layout-anchor" data-pptx-layer="layout" x="1080" y="560" width="80" height="80" fill="#3E7CB1"/>
<g id="kicker-slot" data-pptx-placeholder="body" data-pptx-bounds="120 96 300 44">
<text id="kicker-carrier" data-pptx-carrier="true" x="120" y="128" font-family="Microsoft YaHei, sans-serif" font-size="20" fill="#8FA6BF" letter-spacing="4">{kicker}</text>
</g>
<g id="title-slot" data-pptx-placeholder="title" data-pptx-bounds="120 260 1040 130">
<text id="title-carrier" data-pptx-carrier="true" x="120" y="352" font-family="Microsoft YaHei, sans-serif" font-size="72" font-weight="bold" fill="#FFFFFF">{title}</text>
</g>
<g id="subtitle-slot" data-pptx-placeholder="body" data-pptx-bounds="120 396 900 56">
<text id="subtitle-carrier" data-pptx-carrier="true" x="120" y="432" font-family="Microsoft YaHei, sans-serif" font-size="28" fill="#B8C7D9">{subtitle}</text>
</g>
</svg>'''


def main() -> None:
    key = load_key()
    out_dir = OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    copy = llm_copy(key, TOPIC)
    print(f"[1/3] LLM 文案已生成：{copy}")

    svg_path = out_dir / "slide1.svg"
    svg_path.write_text(contract_svg(copy), encoding="utf-8")

    sys.path.insert(0, str(SKILL_SCRIPTS))
    from svg_to_pptx import create_pptx_with_native_svg
    from svg_to_pptx.drawingml.theme_fonts import infer_master_text_style_spec

    spec, _title_size, _body_size = infer_master_text_style_spec([svg_path])
    pptx_path = out_dir / "deck.pptx"
    create_pptx_with_native_svg(
        [svg_path],
        pptx_path,
        resource_root=out_dir,
        verbose=False,
        master_text_style_spec=spec,
    )
    print(f"[2/3] PPTX 已导出：{pptx_path}（{pptx_path.stat().st_size} 字节）")

    from pptx import Presentation

    deck = Presentation(str(pptx_path))
    texts = [
        shape.text_frame.text[:40]
        for slide in deck.slides
        for shape in slide.shapes
        if shape.has_text_frame and shape.text_frame.text.strip()
    ]
    print(f"[3/3] python-pptx 校验：slides={len(deck.slides)} 文本形状={len(texts)} sample={texts[:2]}")
    assert len(deck.slides) >= 1
    assert texts, "产物不含任何文本形状"
    assert copy["title"] in " ".join(texts), "LLM 生成的主标题未出现在产物中"
    print("E2E PASS")


if __name__ == "__main__":
    main()
