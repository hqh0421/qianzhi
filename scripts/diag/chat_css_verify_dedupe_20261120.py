"""FR-1 验证与 chat.css 串联去重（模块 20 技术方案 §3.1 第二步，一次性工具）。

verify: 两文件括号平衡；跨文件无完全相同选择器（级联冲突预警）；规则计数。
dedupe: chat.css 内 (media, selector) 相同的规则合并为一条、声明按原序串联——
        CSS 后者属性覆盖前者，串联保序即级联等价；不改任何声明值。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "frontend" / "app" / "page.css"
CHAT = ROOT / "frontend" / "app" / "chat.css"


def parse_rules(text: str):
    """返回 [(media, selector, body, raw)]，顶层规则与 media 内规则各一条。"""
    out = []
    lines = text.splitlines(keepends=True)
    i, n = 0, len(lines)

    def depth(line: str) -> int:
        return line.count("{") - line.count("}")

    while i < n:
        s = lines[i].strip()
        if not s or s.startswith("/*") or s.startswith("}"):
            i += 1
            continue
        if s.startswith("@media"):
            header = lines[i].rstrip("\r\n")
            d = depth(lines[i])
            j = i
            while d > 0 and j + 1 < n:
                j += 1
                d += depth(lines[j])
            inner = lines[i + 1 : j]
            k = 0
            while k < len(inner):
                t = inner[k].strip()
                if not t or t.startswith("/*") or t.startswith("}"):
                    k += 1
                    continue
                dd = depth(inner[k])
                m = k
                while dd > 0 and m + 1 < len(inner):
                    m += 1
                    dd += depth(inner[m])
                sel = inner[k].strip().split("{")[0].strip()
                out.append((header.strip(), sel, "".join(inner[k : m + 1]), "".join(inner[k : m + 1])))
                k = m + 1
            i = j + 1
            continue
        if s.startswith("@"):
            d = depth(lines[i])
            j = i
            while d > 0 and j + 1 < n:
                j += 1
                d += depth(lines[j])
            out.append(("", s.split("{")[0].strip(), "".join(lines[i : j + 1]), "".join(lines[i : j + 1])))
            i = j + 1
            continue
        d = depth(lines[i])
        j = i
        while d > 0 and j + 1 < n:
            j += 1
            d += depth(lines[j])
        sel = s.split("{")[0].strip()
        out.append(("", sel, "".join(lines[i : j + 1]), "".join(lines[i : j + 1])))
        i = j + 1
    return out


def norm(sel: str) -> str:
    return re.sub(r"\s+", " ", sel).strip()


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "verify"
    page_text = PAGE.read_text(encoding="utf-8")
    chat_text = CHAT.read_text(encoding="utf-8")
    for name, text in (("page.css", page_text), ("chat.css", chat_text)):
        if text.count("{") != text.count("}"):
            print(f"{name}: BRACE IMBALANCE {text.count('{')}/{text.count('}')} abort")
            sys.exit(1)
    page_rules = parse_rules(page_text)
    chat_rules = parse_rules(chat_text)

    def key(rule):
        media, sel, _body, _raw = rule
        return (media, norm(sel))

    page_keys = {key(r) for r in page_rules if r[1]}
    chat_keys = {key(r) for r in chat_rules if r[1]}
    cross = sorted(page_keys & chat_keys)
    print(f"page_rules={len(page_rules)} chat_rules={len(chat_rules)} cross_file_duplicate_selectors={len(cross)}")
    for media, sel in cross[:15]:
        print(f"  CROSS [{media[:40]}] {sel[:90]}")

    if mode == "dedupe":
        merged: dict = {}
        order: list = []
        for media, sel, body, _raw in chat_rules:
            if not sel:
                continue
            k = key((media, sel, body, body))
            if k in merged:
                merged[k] = (merged[k][0], merged[k][1], merged[k][2] + body)
            else:
                merged[k] = (media, sel, body)
                order.append(k)
        rebuilt = []
        current_media = None
        open_media = False
        for k in order:
            media, sel, body = merged[k]
            if media != current_media:
                if open_media:
                    rebuilt.append("}\n")
                if media:
                    rebuilt.append(media + "\n")
                    open_media = True
                else:
                    open_media = False
                current_media = media
            if open_media:
                rebuilt.append("  " + body.replace("\n", "\n  ").rstrip() + "\n")
            else:
                rebuilt.append(body.rstrip() + "\n")
        if open_media:
            rebuilt.append("}\n")
        text = "\n".join(rebuilt)
        if text.count("{") != text.count("}"):
            print("dedupe produced imbalance, abort write")
            sys.exit(1)
        CHAT.write_text(text, encoding="utf-8", newline="")
        after = parse_rules(CHAT.read_text(encoding="utf-8"))
        print(f"dedupe: chat_rules {len(chat_rules)} -> {len(after)}; lines now {len(text.splitlines())}")
        return
    if cross:
        print("review cross duplicates above (informational)")
    print("verify ok")


if __name__ == "__main__":
    main()
